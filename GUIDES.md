# GUIDES — command cookbook

Quick reference of runnable commands, grouped by scenario.
Full flags: [`docs/cli.md`](docs/cli.md) · Config: [`docs/config.md`](docs/config.md) ·
Install details: [`scripts/README.md`](scripts/README.md).

## 1. First-time setup (per device)

| Command | Purpose |
|---|---|
| `scripts/install.sh` | Linux/Jetson: install package + system deps (ffmpeg, GStreamer, v4l-utils) via `doctor --fix` |
| `scripts\install.cmd` | Windows: same (ffmpeg engine; `install.cmd -WhatIf` to preview) |
| `camstream setup` | Guided: role, cameras, peer, budget → writes `config/` |
| `camstream setup --yes --role tx --sources test:t1 --dest 127.0.0.1 --mode static` | Non-interactive setup |
| `camstream doctor` | Verify health (engines, plugins, cameras, config) |
| `camstream doctor --plan` | Print the fix commands, run nothing |
| `camstream doctor --fix` | Apply the fixes (asks first; `--yes` to skip) |
| `camstream cameras list` | Detect cameras |
| `camstream cameras gen <NAME>` | Generate `config/cameras/<NAME>.json` from a probe |

## 2. Daily use (role comes from config)

| Command | Purpose |
|---|---|
| `camstream start` | Run the configured role (tx / rx / relay) |
| `camstream start --dry-run` | Preview the plan without running |
| `camstream status` | Local instance state |
| `camstream status --tx-host TX_HOST` | Remote TX state (read-only viewer) |
| `camstream stop` | Stop the local instance |
| `camstream stop --tx-host TX_HOST` | Stop a remote TX |

## 3. Transmitter (`camstream tx`)

| Goal | Command |
|---|---|
| Preview plan + port map | `camstream tx --all --dry-run --print-port-map --dest RX_HOST` |
| Interactive (wait for an RX to select) | `camstream tx --dest RX_HOST` |
| Static — stream all sources now | `camstream tx --all --dest RX_HOST --no-control` |
| One camera, profile + overrides | `camstream tx --camera thermal --profile hd --bitrate 3000 --dest RX_HOST --no-control` |
| Broadcast | `camstream tx --all --broadcast --broadcast-address 192.168.1.255 --no-control` |
| Bench without hardware | `camstream tx --source test:t1 --dest 127.0.0.1 --no-control` |
| Real config, fake capture | `camstream tx --all --fake-sources go2 --dest RX_HOST` |
| Jetson hardware encode | add `--encoder nvv4l2h264enc` (untested on real Jetson — see doctor) |

## 4. Receiver (`camstream rx`)

| Goal | Command |
|---|---|
| Interactive (TX selects what streams) | `camstream rx --tx-host TX_HOST` |
| Pick sources without the prompt | `camstream rx --tx-host TX_HOST --source t1,go2` |
| Static listen (no control channel) | `camstream rx --listen --source t1 --port 1234` |
| Record MP4 (stream copy) | add `--record "rec/{source}.mp4"` |
| Headless (no windows, stats only) | add `--headless` |
| List what a TX offers | `camstream rx --tx-host TX_HOST --list-sources` |

## 5. Relay (`camstream relay`)

| Goal | Command |
|---|---|
| Forward TX → GCS | `camstream relay --source TX_HOST:1234 --dest GCS_HOST` |
| Multiple destinations | add `--dest GCS2_HOST` (repeatable) |
| Local preview while forwarding | add `--preview` (then `ffplay udp://127.0.0.1:1235`) |

## 6. Diagnostics

| Command | Purpose |
|---|---|
| `camstream doctor --plan` | Fix plan without changes |
| `camstream doctor --fix` | Apply fixes (apt/winget/pip), then re-verify |
| `camstream speedtest tx --peer RX_HOST --mode monitor --rate 12 --duration 5` | Sustained throughput + loss |
| `camstream speedtest rx --port 1234` | Receiver side of the test |
| `camstream udpcheck send --dest RX_HOST --mbps 8 --seconds 5` | One-way UDP loss (no video) |
| `camstream udpcheck recv --port 1234` | Receiver side |

## 7. Development (local environment)

| Command | Purpose |
|---|---|
| `pip install -e '.[dev,ui]'` | Editable install + pytest + dashboard deps |
| `python -m pytest` | Full suite (loopback + fake sources only) |
| `python -m pytest tests/test_m3_loopback.py` | Control-channel + cross-engine integration |
| `camstream tx --dry-run --print-argv --all` | Print the exact argv each process gets |
| `python -m camstream doctor --json` | Machine-readable health report |

## Common fixes

| Symptom | Fix |
|---|---|
| `no destination` | `--dest RX_HOST`, or set `RX_HOST` in `config/local.env` |
| `element 'x264enc' not found` | `sudo apt install gstreamer1.0-plugins-ugly`, or `--engine ffmpeg` |
| `rtp source ... requires the gstreamer engine` | run with `--engine gst` |
| port busy | `--port <BASE>` / `--source-port ID=PORT`, or stop the other process |
| `busy` on RX select | another RX is the controller; wait, or use `status` as a viewer |
