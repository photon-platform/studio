# PHOTON • `studio` (`photon-platform/studio`)

Unified 3-phase media production, `2560x1440` QHD (VP9-trigger) encoding, 3-tier Google Drive archiving (`gdrive:PHOTON-MEDIA`), and multi-channel YouTube broadcast automation for PHOTON, GEOMETOR (`@geometor`), and `GOR-9` (`@GOR-9-station`).

## Canonical Skill & Subagent

- `skills/studio/SKILL.md`: Authoritative 3-phase workflow (Creative Scripting → Production Rendering → Archive & YouTube Publishing). Automatically loads project conventions from `<repo>/videos/STUDIO.md` or `<repo>/episodes/STUDIO.md`.
- `agents/studio.md`: Unified studio subagent persona synced via `clerk agents sync`.

## Key Modules (`src/photon_platform/studio/`)

- `speak.py` & `script_compiler.py`: Parse `script.scr`/`script.txt` cues (`[bell:...]`, `[sfx:...]`, `[style:...]`, `<pause>`, `[screen:...]`), synthesize narration, emit timing manifests (`.json`, `.srt`, `.vtt`).
- `stage.py`, `svg_utils.py`, `capture.py`, `motion.py`, `engines/`: Slide/SVG stage compilation, headless Chromium viewport capture, and deterministic 2D/3D animation.
- `render.py`, `verify.py`, & `remote.py`: `2560x1440` (`16:9`) and `1080x1920` (`9:16` Shorts) encoding (`30fps` CFR, `-g 90`, `bt709`, 48 kHz AAC), `ffprobe` verification, and Direct-TCP remote NVIDIA GPU (Runpod/Vultr) Blender 5.2 Cycles setup, NVMe sync, remote encode, and MP4 pull.
- `archive.py`, `broadcast.py`, `uploader.py`: Tier-3 scratch purge, Tier-2 Rclone archive sync, YouTube Data API v3 quota ledger, and atomic chunked uploads.
- `__main__.py` & `mcp_server.py`: `studio` CLI (`speak`, `capture`, `render`, `verify`, `archive`, `broadcast`, `remote`).

## Verification Gates (Offline Sandbox)

```bash
uv run --no-sync pytest
ruff check src tests
```
