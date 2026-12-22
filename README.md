# CAMERA-STREAM

One program that carries live camera video between a robot and a ground
station: capture → H.264 → MPEG-TS → UDP → (any transparent IP link) →
decode → display/record. Primary deployment: Jetson TX → VDLINK COFDM →
GCS laptop RX, with an optional relay host. The link is replaceable —
VDLINK is one instance, never part of the code.

- **Engines**: GStreamer (primary — Jetson NVMM hardware path, RTP
  passthrough) and ffmpeg (subprocess baseline). Frames never enter Python.
- **Roles**: `camstream tx | rx | relay` — one binary, one wire contract.
- **Friendly layer**: `setup`, `start`, `status`, `stop` verbs over the same
  core.
- **Diagnostics**: `doctor`, `cameras`, `speedtest`, `udpcheck` subcommands.

## Quickstart

```sh
scripts/install.sh          # Linux/Jetson: one-command setup (Windows: scripts\install.cmd)
camstream setup             # guided: role, cameras, peer, budget → writes config/
camstream start             # run the role from config
camstream status            # local or remote (viewer)
camstream stop
```

Explicit commands (what the verbs dispatch to):

```sh
camstream tx --all --dest RX_HOST --no-control     # static transmitter
camstream rx --tx-host TX_HOST                     # interactive receiver
camstream relay --source TX_HOST:1234 --dest GCS_HOST
```

Hardware-free verification (loopback, fake sources) is built in:

```sh
camstream tx --source test:t1 --no-control --dest 127.0.0.1
camstream rx --listen --source t1 --headless --record --engine ffmpeg
```

## Documentation

| Goal | Start here |
|---|---|
| **Command cookbook (per scenario)** | **[`GUIDES.md`](docs/GUIDES.md)** |
| CLI reference (every command/flag/exit code) | [`docs/cli.md`](docs/cli.md) |
| Configuration schema (`camera-stream.toml`, cameras, local.env) | [`docs/config.md`](docs/config.md) |
| Wire contract v2 (stream format, port map, control protocol) | [`docs/CONTRACT.md`](docs/CONTRACT.md) |
| Transmitter how-to | [`docs/tx.md`](docs/tx.md) |
| Receiver how-to | [`docs/rx.md`](docs/rx.md) |
| Relay how-to | [`docs/relay.md`](docs/relay.md) |
| ffmpeg engine notes | [`docs/ffmpeg-engine.md`](docs/ffmpeg-engine.md) |
| GStreamer engine + NVMM pipelines | [`docs/gstreamer-engine.md`](docs/gstreamer-engine.md) |
| Radio hardware setup | [`docs/VDLINK.md`](docs/VDLINK.md) |
| Firewall diagnosis | [`docs/FIREWALL.md`](docs/FIREWALL.md) |
| Device ops scripts (setup-ip, install) | [`scripts/README.md`](docs/setup.md) |
| Architecture & decision log | [`ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Restructure history | [`docs/history/`](docs/history/) |

## Honest status

Tested cells live in the verification matrix
([ARCHITECTURE.md §15](ARCHITECTURE.md#15-verification-ladder-and-test-matrix)).
Summary: **Windows bench + Linux loopback are exercised by the automated
suite**; the Jetson NVMM hardware path and the VDLINK mesh are implemented
but **not yet validated on real hardware** — the code and docs say so
everywhere it matters.

## Repository layout

```text
src/camstream/     the package (cli, config, contract, spec, cameras,
                   control, engines/{gstreamer,ffmpeg}, runtime, ui, tools)
config/            camera-stream.toml (+.example), cameras/*.json, local.env (ignored)
scripts/           device ops: setup-ip.*, installer (superseded by doctor)
docs/              contract, engines, roles, VDLINK, firewall, history
```

Development happens in the project's local environment: `pip install -e
'.[dev]'` and the loopback-only automated suite (no hardware, no real
network changes).
