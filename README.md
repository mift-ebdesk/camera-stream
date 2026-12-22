# CAMERA-STREAM

One program that carries live camera video between a robot and a ground
station: capture → H.264 → MPEG-TS → UDP → (any transparent IP link) →
decode → display/record. Primary deployment: Jetson TX → radio link → GCS
laptop RX, with an optional relay host. The link is replaceable — no link
or vendor is part of the code.

- **Engines**: GStreamer (primary — Jetson NVMM hardware encode, RTP
  passthrough) and ffmpeg (subprocess baseline). Frames never enter Python.
- **One binary**: `camstream tx | rx | relay` + tools (`doctor`, `cameras`,
  `speedtest`, `udpcheck`) + friendly verbs (`setup`, `start`, `status`,
  `stop`).

## Quickstart

```sh
scripts/install.sh          # Linux/Jetson one-command setup (Windows: scripts\install.cmd)
camstream setup             # guided: role, cameras, peer, budget → writes config/
camstream start             # run the configured role
camstream status            # local, or --tx-host for remote
camstream stop
```

All recipes by scenario: [`docs/GUIDES.md`](docs/GUIDES.md).

## Documentation

| Goal | Start here |
|---|---|
| Command cookbook (per scenario) | [`docs/GUIDES.md`](docs/GUIDES.md) |
| CLI reference (every command/flag/exit code) | [`docs/CLI.md`](docs/CLI.md) |
| Configuration schema | [`docs/CONFIG.md`](docs/CONFIG.md) |
| Wire contract (stream format, port map, control protocol) | [`docs/CONTRACT.md`](docs/CONTRACT.md) |
| Role how-tos (TX / RX / relay) | [`docs/ROLES.md`](docs/ROLES.md) |
| Engine internals (GStreamer / ffmpeg) | [`docs/ENGINES.md`](docs/ENGINES.md) |
| Environment setup, static IP, firewall, radio hardware | [`docs/SETUP.md`](docs/SETUP.md) |
| Architecture (principles, design decisions) | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |

## Status

The automated suite covers loopback and cross-engine paths on Linux. The
Jetson NVMM hardware path and the radio mesh are implemented but not yet
hardware-validated — see the verification matrix in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
