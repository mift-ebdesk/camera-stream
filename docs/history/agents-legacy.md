# Legacy working rules (archived at the v2 cutover)

Local `AGENTS.md` files were never committed (git-ignored); their still-true
content is condensed here for reference. Superseded by the root `AGENTS.md`
describing the v2 layout.

## From `ffmpeg/AGENTS.md` (v1 engine)

- Contract markers that must not drift: H.264 `yuv420p`, no audio, no
  B-frames, MPEG-TS over UDP `pkt_size=1316`, keyframe every second,
  `libx264 veryfast zerolatency sc_threshold=0`, video only.
- Multi-unicast = one encode, duplicated packets; warn above 24 Mbps.
- 5 MHz radio channel: avoid the `max` profile; mesh broadcast unverified —
  fall back to unicast.
- `--bitrate 0` / `--gop 0` follow the profile.
- Launchers resolved paths from their own location (retired in v2 — console
  entry points replace the launcher triplicates).
- v1 engine tests were Windows-only; Linux `.sh` paths were marked untested.

## From `tools/AGENTS.md` (v1 tools)

- Launchers must resolve paths relative to the script location (retired in
  v2).
- Only loopback `127.0.0.1` testing; never touch real IPs, firewalls, DNS or
  radio modules. Agents may only run setup scripts with `-WhatIf` /
  `--what-if`. No test processes or files left behind.
- Runtime output git-ignored: speedtest results, recordings, backup files,
  credentials, `__pycache__`.
- Windows was the tested platform; Linux/Jetson paths were marked untested.
- Documentation in English; legacy CLI/help strings partly Indonesian — new
  docs English, do not broadly rewrite user-facing messages unless asked.
- Line endings per `.gitattributes`: `.ps1`/`.cmd` CRLF; `.sh`/`.py`/`.md`/
  `*.txt` LF.
- speedtest protocol facts (still true, see `camstream/tools/speedtest`):
  little-endian UDP, data magic `VDLT` (sequence, timestamp ms, payload
  length), ping `VDLP`, pong `VDLQ`, telemetry `VDLR`; defaults port 1234,
  payload 1316, ramp max 24 Mbps; multi-RX loopback tests use different
  ports.
- udp-test shares the `VDLT` data format; relay only forwards MPEG-TS, so
  udp-test does not exercise relay forwarding.
- One UDP port cannot serve two receivers on the same host at once.
  `Test-NetConnection` tests TCP only — do not judge UDP reachability with
  it. RX binds `0.0.0.0` for broadcast.
- Port map facts: default media 1234; speedtest may also use 1234 and
  9200+; control is TCP 1236 (v2); module web UI needs TCP 80 outbound.
