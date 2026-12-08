"""Remote NVIDIA GPU Blender 5.2 Cycles QHD rendering & remote MP4 encoding (`studio remote`).

Codifies hard-won operational practices from Runpod RTX 4090 / 5090 headless production runs:
  - Requires **Direct TCP SSH** (`root@<ip> -p <port>`, e.g. Runpod's *SSH over exposed TCP*)
    and immediately flags PTY-only proxy addresses (`*@ssh.runpod.io`, no SCP/SFTP).
  - Syncs scenes onto fast local container NVMe (`/root/<project>`) rather than FUSE network
    volumes (`/workspace`) using `rsync -rz --relative --no-perms --no-owner --no-group`.
  - Installs minimal headless Blender 5.2.2 LTS + `ffmpeg` + `fonts-dejavu-core` in a single
    non-interactive SSH call so the agent never interrupts the user with multi-step prompts.
  - Encodes `2560x1440` QHD MP4s directly on the remote Pod's multi-core CPU and pulls ONLY
    the compact finished `.mp4` (~30–40 MB) or lightweight `.jpg` test previews over WAN.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = [
    "DEFAULT_BLENDER_URL",
    "DEFAULT_SYNC_EXCLUDES",
    "HEADLESS_APT_PACKAGES",
    "RemoteTarget",
    "build_pull_cmd",
    "build_setup_script",
    "build_ssh_cmd",
    "build_sync_cmd",
    "discover_default_ssh_key",
    "parse_ssh_target",
    "remote_exec",
    "remote_pull",
    "remote_setup",
    "remote_sync",
]

DEFAULT_BLENDER_URL = "https://download.blender.org/release/Blender5.2/blender-5.2.2-linux-x64.tar.xz"

HEADLESS_APT_PACKAGES: tuple[str, ...] = (
    "libx11-6",
    "libxxf86vm1",
    "libxfixes3",
    "libxi6",
    "libxrender1",
    "libgl1",
    "libxkbcommon0",
    "libsm6",
    "libice6",
    "ffmpeg",
    "fonts-dejavu-core",
)

DEFAULT_SYNC_EXCLUDES: tuple[str, ...] = (
    "*.igz",
    "*.obj",
    "*.mtl",
    "*.blend",
    "*.blend1",
    "__pycache__",
    ".git",
    ".venv",
    "renders_blender",
)

_KEY_CANDIDATES: tuple[str, ...] = (
    "id_ed25519_runpod",
    "id_ed25519",
    "id_rsa",
)


@dataclass(frozen=True, slots=True)
class RemoteTarget:
    """Parsed Direct-TCP SSH connection target for an ephemeral GPU worker.

    Attributes:
        user: Remote SSH username (typically ``"root"`` on Runpod containers).
        host: Public IPv4/IPv6 address or DNS hostname.
        port: Exposed TCP SSH port (e.g. ``29680`` on Runpod).
        key: Path to the local SSH private key (empty-passphrase recommended).
        is_proxy: True when the target uses Runpod's PTY-only ``ssh.runpod.io`` proxy.
    """

    user: str
    host: str
    port: int = 22
    key: Path | None = None
    is_proxy: bool = False

    @property
    def user_host(self) -> str:
        return f"{self.user}@{self.host}"


def discover_default_ssh_key(ssh_dir: Path | None = None) -> Path | None:
    """Return the preferred existing SSH private key (`id_ed25519_runpod` -> `id_ed25519` -> `id_rsa`)."""
    base = ssh_dir if ssh_dir is not None else (Path.home() / ".ssh")
    for name in _KEY_CANDIDATES:
        cand = base / name
        if cand.is_file():
            return cand
    return None


def parse_ssh_target(
    raw: str,
    *,
    port: int | None = None,
    key: Path | None = None,
    ssh_dir: Path | None = None,
) -> RemoteTarget:
    """Parse a raw target string (`root@ip:port`, `root@ip`, or pasted `ssh root@ip -p port -i key`).

    Raises:
        ValueError: If the target string cannot be parsed into a valid host.
    """
    text = raw.strip()
    if not text:
        msg = "SSH target string cannot be empty."
        raise ValueError(msg)

    parsed_port = port
    parsed_key = key
    user_host = ""

    if text.startswith("ssh "):
        tokens = shlex.split(text)[1:]
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if tok == "-p" and i + 1 < len(tokens):
                if parsed_port is None:
                    parsed_port = int(tokens[i + 1])
                i += 2
            elif tok == "-i" and i + 1 < len(tokens):
                if parsed_key is None:
                    p_cand = Path(tokens[i + 1]).expanduser()
                    # Runpod's copy button hardcodes ~/.ssh/id_ed25519 even when a dedicated key exists
                    if p_cand.is_file():
                        parsed_key = p_cand
                i += 2
            elif tok.startswith("-"):
                i += 2 if tok in ("-o", "-l", "-F", "-J") else 1
            else:
                user_host = tok
                i += 1
    else:
        user_host = text

    # Support host:port shorthand (e.g. root@213.173.102.232:29680)
    m_hp = re.match(r"^(?:(?P<user>[^@\s]+)@)?(?P<host>[^:\s]+)(?::(?P<port>\d+))?$", user_host)
    if not m_hp:
        msg = f"Could not parse SSH target: {raw!r}"
        raise ValueError(msg)

    user = m_hp.group("user") or "root"
    host = m_hp.group("host")
    if parsed_port is None and m_hp.group("port"):
        parsed_port = int(m_hp.group("port"))

    resolved_port = parsed_port if parsed_port is not None else 22
    resolved_key = parsed_key if parsed_key is not None else discover_default_ssh_key(ssh_dir=ssh_dir)
    is_proxy = host.lower().endswith("ssh.runpod.io")

    return RemoteTarget(
        user=user,
        host=host,
        port=resolved_port,
        key=resolved_key,
        is_proxy=is_proxy,
    )


def _ssh_base_args(target: RemoteTarget, *, keepalive: bool = False) -> list[str]:
    args = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "ConnectTimeout=15",
    ]
    if keepalive:
        args.extend(["-o", "ServerAliveInterval=30"])
    if target.key is not None:
        args.extend(["-i", str(target.key)])
    if target.port != 22:
        args.extend(["-p", str(target.port)])
    return args


def build_ssh_cmd(target: RemoteTarget, remote_cmd: str, *, keepalive: bool = True) -> list[str]:
    """Construct a prefix-matchable non-interactive Direct-TCP SSH command list."""
    if target.is_proxy:
        msg = (
            f"Target {target.user_host!r} uses Runpod's PTY-only proxy (ssh.runpod.io, no SCP/SFTP). "
            "Copy the 'SSH over exposed TCP' line (ssh root@<ip> -p <port>) from Runpod Connect instead."
        )
        raise ValueError(msg)
    return [*_ssh_base_args(target, keepalive=keepalive), target.user_host, remote_cmd]


def build_setup_script(blender_url: str = DEFAULT_BLENDER_URL) -> str:
    """Return a single idempotent remote shell script installing Blender 5.2 + ffmpeg + libs."""
    pkgs = " ".join(HEADLESS_APT_PACKAGES)
    q_url = shlex.quote(blender_url)
    return (
        "set -euo pipefail; "
        "nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv; "
        "DEBIAN_FRONTEND=noninteractive apt-get update -qq; "
        f"DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends {pkgs}; "
        "if [ ! -x /usr/local/bin/blender-5.2 ]; then "
        f"curl -fSL {q_url} -o /tmp/blender-5.2.2.tar.xz && "
        "mkdir -p /opt/blender-5.2 && "
        "tar -xf /tmp/blender-5.2.2.tar.xz --strip-components=1 -C /opt/blender-5.2 && "
        "ln -sf /opt/blender-5.2/blender /usr/local/bin/blender-5.2 && "
        "rm -f /tmp/blender-5.2.2.tar.xz; "
        "fi; "
        "blender-5.2 --version | head -n 2; "
        "which ffmpeg rsync; "
        "python3 -c 'import PIL, numpy; print(\"PIL+numpy OK\", PIL.__version__, numpy.__version__)'; "
        "df -h /"
    )


def build_sync_cmd(
    target: RemoteTarget,
    repo_dir: Path,
    rel_paths: list[str],
    *,
    remote_dir: str | None = None,
    excludes: tuple[str, ...] = DEFAULT_SYNC_EXCLUDES,
) -> list[str]:
    """Construct a FUSE-safe `rsync` push command targeting local container NVMe (`/root/<repo>`)."""
    if target.is_proxy:
        msg = (
            f"Cannot rsync to Runpod proxy {target.user_host!r} (no SCP/SFTP). "
            "Use the 'SSH over exposed TCP' Direct-TCP endpoint (ssh root@<ip> -p <port>)."
        )
        raise ValueError(msg)

    root = repo_dir.resolve()
    dest_dir = (remote_dir or f"/root/{root.name}").rstrip("/")
    ssh_rsh = " ".join(shlex.quote(a) for a in _ssh_base_args(target, keepalive=False))

    cmd = ["rsync", "-rz", "--relative", "--no-perms", "--no-owner", "--no-group"]
    for pattern in excludes:
        cmd.append(f"--exclude={pattern}")
    cmd.extend(["-e", ssh_rsh])
    for rel in rel_paths:
        clean_rel = rel.lstrip("/")
        cmd.append(f"{root}/./{clean_rel}")
    cmd.append(f"{target.user_host}:{dest_dir}/")
    return cmd


def build_pull_cmd(
    target: RemoteTarget,
    remote_path: str,
    local_path: Path,
) -> list[str]:
    """Construct a FUSE-safe `rsync` pull command for encoded MP4 masters or JPG previews."""
    if target.is_proxy:
        msg = (
            f"Cannot rsync from Runpod proxy {target.user_host!r} (no SCP/SFTP). "
            "Use the 'SSH over exposed TCP' Direct-TCP endpoint (ssh root@<ip> -p <port>)."
        )
        raise ValueError(msg)

    ssh_rsh = " ".join(shlex.quote(a) for a in _ssh_base_args(target, keepalive=False))
    return [
        "rsync",
        "-P",
        "-r",
        "--no-perms",
        "--no-owner",
        "--no-group",
        "-e",
        ssh_rsh,
        f"{target.user_host}:{remote_path}",
        str(local_path),
    ]


def _run_cmd(cmd: list[str], *, dry_run: bool = False) -> dict[str, Any]:
    if dry_run:
        return {"ok": True, "dry_run": True, "cmd": cmd}
    proc = subprocess.run(cmd, check=False)
    return {"ok": proc.returncode == 0, "returncode": proc.returncode, "cmd": cmd}


def remote_setup(
    target: RemoteTarget,
    *,
    blender_url: str = DEFAULT_BLENDER_URL,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Bootstrap Blender 5.2 LTS, ffmpeg, fonts, and headless libs on a remote NVIDIA GPU worker."""
    cmd = build_ssh_cmd(target, build_setup_script(blender_url=blender_url), keepalive=True)
    return _run_cmd(cmd, dry_run=dry_run)


def remote_sync(
    target: RemoteTarget,
    repo_dir: Path,
    rel_paths: list[str],
    *,
    remote_dir: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Sync minimal project scene/scripts/audio payloads onto remote local NVMe (`/root/<repo>`)."""
    cmd = build_sync_cmd(target, repo_dir, rel_paths, remote_dir=remote_dir)
    return _run_cmd(cmd, dry_run=dry_run)


def remote_exec(
    target: RemoteTarget,
    remote_cmd: str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute a Blender render or remote MP4 encode command over Direct-TCP SSH."""
    cmd = build_ssh_cmd(target, remote_cmd, keepalive=True)
    return _run_cmd(cmd, dry_run=dry_run)


def remote_pull(
    target: RemoteTarget,
    remote_path: str,
    local_path: Path,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Download a finished MP4 master or diagnostic JPG preview from the remote worker."""
    if not dry_run:
        local_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_pull_cmd(target, remote_path, local_path)
    return _run_cmd(cmd, dry_run=dry_run)
