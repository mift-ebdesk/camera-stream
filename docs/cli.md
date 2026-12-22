# CLI reference

One binary: `camstream <COMMAND> [flags]`. Global flags work on every
command; role commands (`tx`, `rx`, `relay`) stream; tools diagnose; verbs
are the friendly layer. The full machine-readable surface is
`camstream --help` / `<command> --help` — this document is the reference.

## Global flags (all commands)

| Flag | Meaning |
|---|---|
| `--config PATH` | config file (default `./config/camera-stream.toml`, or `$CAMSTREAM_CONFIG`) |
| `--engine auto\|gst\|ffmpeg` | engine choice; `auto` = gst when usable, else ffmpeg |
| `--dry-run` | print the resolved plan (sources, port map, destinations) and exit |
| `--no-ui` | disable the live dashboard (plain 1/s lines; automatic when output is redirected) |
| `--yes` | assume yes for prompts |
| `-v` / `--verbose` | info-level logging |
| `--debug` | full traceback + env versions on errors (also `CAMSTREAM_DEBUG=1`) |
| `--version` | version + detected engines |

Errors print one actionable line + hint on stderr and exit **2**; a failed
streaming run exits **1**; Ctrl+C exits **130** (or the run's own code).

## Roles

### `camstream tx` — transmitter

Sources: `--source ID[,ID]` (config ids or ad-hoc `v4l2:DEVICE`,
`rtp:ADDR[:PORT]`, `test:NAME`) · `--all` · `--camera NAME` ·
`--list-sources` · `--fake-sources ID[,ID]`.
Mode: default interactive (control on); `--no-control` static ·
`--idle-timeout SEC` · `--control-port PORT` · `--token` / `--token-env KEY`.
Destinations: `--dest IP[:PORT]` (repeatable/comma; credential keys
resolved) or `--broadcast` + `--broadcast-address` — mutually exclusive;
falls back to `[tx].destinations` in config.
Video: `--profile lr|hd|max|custom` · `--bitrate KBPS` (0 = follow) ·
`--gop N` (0 = fps) · `--encoder auto|x264enc|nvv4l2h264enc|libx264`.
Ports/misc: `--port BASE` · `--source-port ID=PORT` · `--print-port-map` ·
`--print-argv` (with `--dry-run`) · `--preview`.

### `camstream rx` — receiver

Control: `--tx-host HOST` (interactive) or `--listen` (static) ·
`--control-port PORT` · `--token` / `--token-env KEY`.
Selection: prompt by default; `--source ID[,ID]` bypass · `--list-sources`.
Ports: auto from the TX-advertised map (interactive); `--port BASE` /
`--source-port ID=PORT` / `--bind ADDR` (static).
Output: display default · `--headless` · `--record [TEMPLATE]`
(`{source}` placeholder; MP4 stream-copy) · `--record-dir DIR` /
`CAMSTREAM_RECORD_DIR`.

### `camstream relay` — forwarder

`--source HOST[:PORT]` (required) · `--dest IP[:PORT]` (repeatable,
private/loopback IPv4 only) · `--broadcast` + `--broadcast-address` ·
`--bind` · `--port` · `--preview [PORT]`. Engine-free datagram forwarder:
MPEG-TS validation, loop prevention, no decode.

## Tools

| Command | Purpose |
|---|---|
| `camstream doctor [--engine E] [--plan] [--fix] [--json]` | health checks; `--plan` prints the fix commands (what-if); `--fix` applies them (with confirmation, `--yes` to skip) and re-verifies; exit = failed critical count (cap 125) |
| `camstream cameras list\|probe DEV\|gen NAME [--device DEV]\|show NAME` | enumerate / probe / generate `config/cameras/NAME.json` |
| `camstream speedtest tx\|rx [flags]` | VDLT throughput test (`tx --mode monitor --rate N`); writes `results/speedtest-*.json` (`--result-dir`, `$CAMSTREAM_RESULT_DIR`); `tx --help` for all flags |
| `camstream udpcheck send\|recv [flags]` | one-way loss check; `send --dest IP:PORT --mbps N --seconds S --payload B` |

## One-command install (Linux / Jetson / Windows)

```sh
scripts/install.sh        # Linux/Jetson: python check → pip install → doctor --fix
scripts\install.cmd       # Windows: same, ffmpeg engine (winget Gyan.FFmpeg)
scripts\install.cmd -WhatIf
```

The scripts only solve the chicken-and-egg (Python + pip) and delegate to
`camstream doctor --fix` — the doctor's checks are the single dependency
list. PEP 668 systems (Ubuntu 23+/Debian 12) get an explanation of the
`pipx` / `--break-system-packages` options instead of silent system changes.

## Verbs (friendly layer)

| Verb | Behavior |
|---|---|
| `camstream setup [--role R] [--sources S] [--dest IP] [--max-mbps N] [--mode M] [--force]` | writes `config/camera-stream.toml` + merges `local.env`; prompts on a TTY, flags+`--yes` for zero prompts; ends with a UDP probe |
| `camstream start` | runs the role from config; registers a pidfile for status/stop |
| `camstream status [--tx-host HOST]` | local instance state, or remote TX as a read-only viewer |
| `camstream stop [--tx-host HOST]` | local SIGINT, or protocol `stop` to a remote TX |

## Environment variables

| Var | Meaning |
|---|---|
| `CAMSTREAM_CONFIG` | default config path |
| `CAMSTREAM_ROLE` / `CAMSTREAM_TX_MODE` / `CAMSTREAM_RECORD_DIR` | config overrides (see precedence below) |
| `CAMSTREAM_MAX_MBPS` / `CAMSTREAM_MEDIA_BASE` / `CAMSTREAM_CONTROL_PORT` | numeric config overrides |
| `CAMSTREAM_RESULT_DIR` | speedtest result directory (default `results/`) |
| `CAMSTREAM_DEBUG` | `1` = tracebacks on errors |
| `CAMSTREAM_TOKEN` | control token (also a `local.env` key) |

Precedence everywhere: CLI flag > environment > config file > built-in
default.
