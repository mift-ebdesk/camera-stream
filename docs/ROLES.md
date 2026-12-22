# ROLES

Role how-tos. Recipes by scenario: [GUIDES.md](GUIDES.md) · Flags:
[CLI.md](CLI.md) · Wire contract: [CONTRACT.md](CONTRACT.md).

## TX

Transmit camera/synthetic sources: capture → H.264 → MPEG-TS → UDP to one
or more destinations.

### Prerequisites

- `camstream doctor` green for the chosen engine.
- Config with `[sources.*]` + `[tx].sources` (or ad-hoc `--source` flags),
  and a destination (`--dest` or `RX_HOST` in `config/local.env`).
- Camera profiles in `config/cameras/` for named `v4l2` sources.

### Steps

```sh
camstream tx --all --dry-run --print-port-map --dest RX_HOST   # preview
camstream tx --dest RX_HOST                                    # interactive: wait for an RX
camstream tx --all --dest RX_HOST --no-control                 # static: stream now
camstream tx --camera thermal --profile hd --dest RX_HOST --no-control
camstream tx --source test:t1 --dest 127.0.0.1 --no-control    # bench, no hardware
```

### Verification

- Dry-run prints sources, port map and the bitrate guard verdict.
- Dashboard/summary shows per-source frame counts; loopback with an RX must
  exceed 20 fps on every profile.

### Troubleshooting

| Symptom | Fix |
|---|---|
| `no destination` | `--dest`, `RX_HOST` in `config/local.env`, or `[tx].destinations` |
| `element 'x264enc' not found` | install gstreamer1.0-plugins-ugly, or `--engine ffmpeg` |
| `rtp source ... requires the gstreamer engine` | run with `--engine gst` |
| port busy | `--port` / `--source-port ID=PORT`, or stop the other process |
| camera rejected capture size | another `--profile`, or `camstream cameras gen` |

## RX

Receive MPEG-TS/UDP, decode, display and/or record MP4 (stream copy).

### Prerequisites

- Interactive mode: TX running with its control port reachable.
- Static mode: the TX port map (`camstream tx --print-port-map`).

### Steps

```sh
camstream rx --tx-host TX_HOST                                  # interactive: pick sources
camstream rx --tx-host TX_HOST --source t1,go2 --headless       # no prompt, no windows
camstream rx --tx-host TX_HOST --record "rec/{source}.mp4"      # + MP4 stream copy
camstream rx --listen --source t1 --port 1234                   # static, no control channel
```

Interactive RX reads the advertised port map, starts only confirmed-active
sources, and sends `stop` on exit. Extra connections stay as read-only
viewers.

### Verification

- Recording: `ffprobe` must report h264 at the profile resolution, fps > 20
  on loopback.
- `camstream status --tx-host TX_HOST` shows the TX state as a viewer.

### Troubleshooting

| Symptom | Fix |
|---|---|
| `no selected source started on TX` | see the TX log; `source_error` carries the reason |
| `busy` on select | another RX is the controller; wait or stay as a viewer |
| `cannot reach TX control` | TX not running interactively, or use `--listen` |
| no video, no errors | check TX is streaming and the port matches the port map |

## Relay

Forward MPEG-TS/UDP datagrams unchanged (engine-free; no decode, no
encode).

### Prerequisites

- Reachability: relay → TX (upstream) and relay → RX (downstream).
- Destinations must be **private or loopback IPv4** (contract rule).

### Steps

```sh
camstream relay --source TX_HOST:1234 --dest GCS_HOST
camstream relay --source TX_HOST:1234 --dest GCS_HOST --preview   # + ffplay udp://127.0.0.1:1235
```

### Verification

- Live table (or `-v` log lines): received / forwarded / dropped_invalid /
  dropped_loop / bytes.

### Troubleshooting

| Symptom | Fix |
|---|---|
| `relay source must be private or loopback IPv4` | contract rule — relay lives on the private side |
| `cannot resolve relay destination` | literal IP or a key from `config/local.env` |
| nothing forwarded | confirm TX streams to the relay port; check firewall (`docs/SETUP.md` #3-firewall) |
