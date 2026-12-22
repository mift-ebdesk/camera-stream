# GUIDES — command cookbook

Quick reference of runnable commands, grouped by scenario.
Full flags: [CLI.md](CLI.md) · Config: [CONFIG.md](CONFIG.md) ·
Install details: [setup.md](setup.md).

## 1. First-time setup (per device)

| Command | Purpose |
|---|---|
| `scripts/install.sh` | Linux/Jetson: install package + system deps (ffmpeg, GStreamer, v4l-utils) via `doctor --fix` |
| `scripts\install.cmd` | Windows: same (ffmpeg engine; `install.cmd -WhatIf` to preview) |
| `camstream setup` | Guided: role, cameras, peer, budget → writes `config/` |
| `camstream setup --yes --role tx --sources test:t1 --dest 127.0.0.1 --mode static` | Non-interactive setup |
| `camstream doctor` | Verify health (engines, plugins, cameras, config) |
| `camstream cameras list` | Detect cameras |
| `camstream cameras gen <NAME>` | Generate `config/cameras/<NAME>.json` from a probe |

## 2. If `camstream` is not found (PATH)

`pip install --user` puts the command in the user bin dir, which may not be
on your `PATH`. Every command also works through the interpreter directly:

| Command | Purpose |
|---|---|
| `python3 -m camstream doctor` | Run any command via the interpreter — always works |
| Windows: `py -m camstream doctor` | same |
| `python3 -m site --user-base` | print the bin dir where the script was installed |
| `export PATH="$HOME/.local/bin:$PATH"` | Linux/Jetson: make `camstream` visible (add to `~/.bashrc` to persist) |
| Windows: add `%APPDATA%\Python\Scripts` to `PATH` | same |

`camstream doctor` warns when the command is not on PATH.

## 3. Daily use (role comes from config)

| Command | Purpose |
|---|---|
| `camstream start` | Run the configured role (tx / rx / relay) |
| `camstream start --dry-run` | Preview the plan without running |
| `camstream status` | Local instance state |
| `camstream status --tx-host TX_HOST` | Remote TX state (read-only viewer) |
| `camstream stop` | Stop the local instance |
| `camstream stop --tx-host TX_HOST` | Stop a remote TX |

## 4. Change configuration

Two ways: re-run the guided setup, or edit the files directly. Either way,
restart the running instance afterwards (`camstream stop` → `camstream start`).

| Goal | Command / edit |
|---|---|
| Switch role (tx ↔ rx ↔ relay) | `camstream setup --yes --role rx` (writes a fresh `camera-stream.toml`) |
| Change peer IP | edit `config/local.env` (`RX_HOST` / `TX_HOST`), or `camstream setup --yes --dest NEW_IP` |
| Change link budget | `camstream setup --yes --max-mbps 12` or edit `[link].max_mbps` |
| Change mode (interactive ↔ static) | `camstream setup --yes --mode static` or edit `[tx].mode` |
| Change / add sources | edit `[tx].sources` + `[sources.*]`, or `camstream cameras gen NAME` |
| Change go2 interface | edit `[sources.go2].iface` (Jetson: multicast route defaults to Wi-Fi — `iface` is mandatory) |
| Validate after editing | `camstream doctor` + `camstream start --dry-run` |

Notes:

- Precedence: CLI flag > environment (`CAMSTREAM_*`) > config file > default.
  Example: `camstream tx --dest OTHER_HOST` overrides the configured peer for
  that run only.
- `setup --yes` rewrites `camera-stream.toml` but preserves `local.env`
  values unless `--force`.
- `setup` for the `rx` role writes the peer as `TX_HOST`; for `tx`/`relay`
  as `RX_HOST`.

## 5. Uninstall

| Step | Command |
|---|---|
| 1. Stop running instances | `camstream stop` |
| 2. Remove the package | `python3 -m pip uninstall camstream` (Windows: `py -m pip uninstall camstream`) |
| 3. Optional: remove site config + credentials | `rm -rf config/` — contains `local.env`; delete only if you do not need the addresses |
| 4. Optional: remove recordings / results | `rm -rf record/ results/` |
| 5. Optional: remove the PATH line | delete the `~/.local/bin` export from `~/.bashrc` |

Notes:

- Your source checkout is **not** touched by pip — delete the folder
  yourself if you want it gone.
- System packages (ffmpeg, GStreamer, v4l-utils) are **not** removed — they
  are shared with the OS; remove only if you know why.
- If you installed inside a venv: delete the venv folder instead of step 2.
- Re-install anytime: `scripts/install.sh`.

## 6. Transmitter (`camstream tx`)

| Goal | Command |
|---|---|
| Preview plan + port map | `camstream tx --all --dry-run --print-port-map --dest RX_HOST` |
| Interactive (wait for an RX to select) | `camstream tx --dest RX_HOST` |
| Static — stream all sources now | `camstream tx --all --dest RX_HOST --no-control` |
| One camera, profile + overrides | `camstream tx --camera thermal --profile hd --bitrate 3000 --dest RX_HOST --no-control` |
| Broadcast | `camstream tx --all --broadcast --broadcast-address 192.168.1.255 --no-control` |
| Bench without hardware | `camstream tx --source test:t1 --dest 127.0.0.1 --no-control` |
| Real config, fake capture | `camstream tx --all --fake-sources go2 --dest RX_HOST` |
| Robot camera (RTP passthrough — no encode, ~14 fps native) | config `[sources.go2]` with `iface = "enP8p1s0"`; then `camstream tx --source go2 --no-control --dest RX_HOST` (Jetson: the multicast route defaults to Wi-Fi — `iface` is mandatory) |
| Jetson hardware encode | add `--encoder nvv4l2h264enc` (unavailable on JetPack 6.2 without DeepStream — doctor says so) |

## 7. Receiver (`camstream rx`)

| Goal | Command |
|---|---|
| Interactive (TX selects what streams) | `camstream rx --tx-host TX_HOST` |
| Pick sources without the prompt | `camstream rx --tx-host TX_HOST --source t1,go2` |
| Static listen (no control channel) | `camstream rx --listen --source t1 --port 1234` |
| Record MP4 (stream copy) | add `--record "rec/{source}.mp4"` |
| Headless (no windows, stats only) | add `--headless` |
| List what a TX offers | `camstream rx --tx-host TX_HOST --list-sources` |

## 8. Relay (`camstream relay`)

| Goal | Command |
|---|---|
| Forward TX → GCS | `camstream relay --source TX_HOST:1234 --dest GCS_HOST` |
| Multiple destinations | add `--dest GCS2_HOST` (repeatable) |
| Local preview while forwarding | add `--preview` (then `ffplay udp://127.0.0.1:1235`) |

## 9. Diagnostics

| Command | Purpose |
|---|---|
| `camstream doctor --plan` | Fix plan without changes |
| `camstream doctor --fix` | Apply fixes (apt/winget/pip), then re-verify |
| `camstream speedtest tx --peer RX_HOST --mode monitor --rate 12 --duration 5` | Sustained throughput + loss |
| `camstream speedtest rx --port 1234` | Receiver side of the test |
| `camstream udpcheck send --dest RX_HOST --mbps 8 --seconds 5` | One-way UDP loss (no video) |
| `camstream udpcheck recv --port 1234` | Receiver side |

## 10. Development (local environment)

| Command | Purpose |
|---|---|
| `pip install -e '.[dev,ui]'` | Editable install + pytest + dashboard deps |
| `python -m pytest` | Full suite (loopback + fake sources only) |
| `python -m pytest tests/test_m3_loopback.py` | Control-channel + cross-engine integration |
| `camstream tx --dry-run --print-argv --all` | Print the exact argv each process gets |
| `python -m camstream doctor --json` | Machine-readable health report |

## Common fixes

Detailed diagnosis and fixes live in [ROLES.md](ROLES.md)
(Troubleshooting per role) — or just run `camstream doctor --plan`.
