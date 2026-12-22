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
| CLI reference (every command/flag/exit code) | [`docs/cli.md`](docs/cli.md) |
| Configuration schema | [`docs/config.md`](docs/config.md) |
| Wire contract (stream format, port map, control protocol) | [`docs/CONTRACT.md`](docs/CONTRACT.md) |
| Role how-tos | [`docs/tx.md`](docs/tx.md) · [`docs/rx.md`](docs/rx.md) · [`docs/relay.md`](docs/relay.md) |
| Engine internals | [`docs/gstreamer-engine.md`](docs/gstreamer-engine.md) · [`docs/ffmpeg-engine.md`](docs/ffmpeg-engine.md) |
| Environment setup & device ops | [`docs/setup.md`](docs/setup.md) · [`docs/FIREWALL.md`](docs/FIREWALL.md) |
| Radio link hardware | [`docs/VDLINK.md`](docs/VDLINK.md) |
| Architecture (principles, design decisions) | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |

## Status

The automated suite covers loopback and cross-engine paths on Linux. The
Jetson NVMM hardware path and the radio mesh are implemented but not yet
hardware-validated — see the verification matrix in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
