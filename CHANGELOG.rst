changelog
=========

0.3.0
-----
*2026-12-07*

**added**

- **Remote NVIDIA GPU Cycles Production (`studio remote`)**: Added ``photon_platform.studio.remote`` and CLI subcommands (``setup``, ``sync``, ``exec``, ``pull``) for Direct-TCP SSH GPU workers (Runpod RTX 4090/5090, Vultr L40S, LAN), with automatic ``ssh.runpod.io`` PTY-only proxy rejection, container local NVMe (``/root/<repo>``) FUSE-safe ``rsync`` flags, one-call Blender 5.2.2 LTS + ``ffmpeg`` + fonts bootstrap, and remote Pod MP4 encoding.
- **Canonical Skill & Agent Playbook**: Added Phase 2b (Remote NVIDIA GPU Blender Cycles QHD Pipeline) to ``skills/studio/SKILL.md``, ``agents/studio.md``, and ``GEMINI.md`` covering Direct-TCP SSH, OptiX GPU-only tiles, 10-second JPG calibration gates, binary-halving 30 fps slot waves, and compact MP4 pulls.
- **Regression Tests**: Added ``test_remote_target_parsing_and_proxy_guard`` in ``tests/test_studio_unification.py``.

0.2.0
-----
*2026-11-29*

**changed**

- **Unified ``GeometorStage`` Broadcast Pipeline**: Updated ``stage.py`` and ``svg_utils.py`` to load canonical ``geometor-svg.css`` and ``geometor-stage.js`` (``GeometorStageUtils.ensureTickInfrastructure``), apply ``data-geom-theme="broadcast"`` with toolbar suppression for canonical ``.geometor-svg`` plates, and wire ``slide.coincide_ids`` highlighting in ``STAGE_HTML_TEMPLATE``.
- **Regression Tests**: Added ``test_studio_uses_canonical_geometor_stage_and_applies_coincide_ids`` in ``tests/test_studio_unification.py``.

0.1.0
-----
*2026-11-12*

**added**

- Unified 3-Phase Media Studio pipeline (``stage.py``, ``motion.py``, ``speak.py``, ``svg_utils.py``, ``render.py``, ``verify.py``, ``archive.py``, ``broadcast.py``, ``uploader.py``, and ``mcp_server.py``) for native ``2560x1440`` QHD slide and motion production.
- Added multi-channel YouTube broadcast guardrails, Rclone ``gdrive:PHOTON-MEDIA`` archiving, and ``STUDIO.md`` project overlay resolution.
- Consolidated canonical ``studio`` skill and ``studio`` subagent while retiring legacy duplicate presenter/podcaster/shorts skill copies.
