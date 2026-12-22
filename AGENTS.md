# AGENTS.md — knowledge base for AI agents

This file is the knowledge base for AI agents working in this repository. It
is committed so every clone (laptop, Jetson, GCS) carries it. The committed
documentation is authoritative for content: `docs/` — start at `README.md`,
then `docs/GUIDES.md` (recipes), `docs/CONTRACT.md` (wire format),
`docs/ARCHITECTURE.md` (design).

## What this project is

`camstream` — one Python program that streams live camera video as
H.264/MPEG-TS over UDP between a robot and a ground station. Roles: `tx`,
`rx`, `relay`. Engines: GStreamer (primary, Jetson NVMM) and ffmpeg
(subprocess). Python is the control plane only — video frames never enter
Python. No ROS, no link/vendor dependencies in the core.

## Layout map

- `src/camstream/` — `cli/` (argparse + verbs), `config/` (precedence
  loader), `contract.py` (wire rules), `spec.py`, `cameras/`, `control/`
  (protocol v2), `engines/{gstreamer,ffmpeg}/`, `runtime/` (supervision,
  relay, doctor, pidstate), `ui/` (wizard, dashboard), `tools/`
  (speedtest, udpcheck).
- `config/` — site config: `camera-stream.toml` (example committed),
  `cameras/*.json`, `local.env` (ignored), `run/` pidfiles (ignored).
- `docs/` — all documentation; `scripts/` — device ops (`install.*`,
  `setup-ip.*`).
- `tests/` — loopback suite. Local environment only: it is git-ignored and
  NOT published on GitHub (restore locally with
  `git checkout 9e399ec -- tests` if ever needed).

## Hard rules (each has automated enforcement or a doc gate)

1. Test only against loopback `127.0.0.1` with fake sources. Never touch
   real IPs, firewalls, DNS or radio modules. Ops scripts only with
   `--what-if` / `-WhatIf`.
2. Frames never enter Python — no PyAV, no cv2, no per-frame loops
   (enforced by `tests/test_p2_no_frame_libs.py`).
3. `camstream/tools/**` imports only stdlib + `camstream.config` +
   `camstream.contract` (enforced by `tests/test_layering.py`).
4. No link/vendor symbols in `src/` (enforced by `tests/test_no_vdlink.py`).
5. `docs/CONTRACT.md` is the wire truth; changing it is a contract revision,
   not a refactor (`tests/test_contract_doc.py` keeps doc and code aligned).
6. UX is skin: wizard/dashboard/verbs only read/write config and render
   runtime state.
7. User-facing strings in English. Line endings per `.gitattributes`
   (`.ps1`/`.cmd` CRLF; the rest LF).
8. Every failure prints one actionable hint; tracebacks only with `--debug`.

## Commands

- Fresh device: `scripts/install.sh` / `scripts\install.cmd` (bootstrap →
  `camstream doctor --fix`; no venv by design).
- Development: `pip install -e '.[dev,ui]'` then `python -m pytest`
  (loopback-only suite).
- Health: `camstream doctor [--plan | --fix | --json]`.

## Branch model

- `main` — active development (v2).
- `old-version` — frozen first-generation codebase, reference only; do
  not develop on it.
- Tag `v2.0.0-alpha.1` marks the cutover commit.

## Documentation rules

- All docs live in `docs/` except root `README.md`; this file stays at root.
- One template: how-tos (Purpose / Prerequisites / Steps / Verification /
  Troubleshooting), references (short sections, tables), cookbook (`GUIDES`,
  tables only).
- Single-home facts: wire format in CONTRACT, flags in cli.md, recipes in
  GUIDES, config in config.md, principles in ARCHITECTURE — other docs link,
  never restate.
- History lives in git (branch `old-version`), not in prose: docs never
  reference previous versions or migration steps.
