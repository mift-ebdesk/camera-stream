# VDLINK stream contract

This document is the single source of truth for the stream format, profiles, ports, and behavior that every engine (`ffmpeg/` and `gstreamer/`) must follow.

## Purpose

Ensure that a TX from any engine can be received by an RX from any engine, and provide a shared reference for relay, speedtest, and udp-test.

## Prerequisites

- Understand the roles: TX captures and sends, RX receives and displays or records, relay forwards.
- The VDLINK module pair acts as a transparent Layer 2 Ethernet link with a maximum throughput of 24 Mbps per node.

## Video contract

| Item | Required value |
|---|---|
| Codec | H.264, pixel format `yuv420p` |
| Audio | None |
| B-frames | None (`-bf 0`, `tune=zerolatency`) |
| Container | MPEG-TS |
| Transport | UDP, `pkt_size=1316` |
| Default destination port | `1234` |
| Keyframe | Every 1 second; GOP = fps unless configured otherwise |
| Encoding | `libx264`, `preset=veryfast`, `sc_threshold=0` |
| Stream map | Video only (`-map 0:v:0`) |

## Profiles

| Profile | Resolution | FPS | Bitrate | GOP |
|---|---|---|---|---|
| `lowlatency` (default) | 1280x720 | 30 | 3 Mbps | 30 |
| `hq` | 1920x1080 | 30 | 8 Mbps | 30 |
| `lr` | 640x360 | 30 | 1 Mbps | 30 |

- `--bitrate` (kbps) overrides the profile bitrate; `0` means use the profile value.
- `--gop` overrides the default GOP; `0` means follow fps.
- If the module channel bandwidth is 5 MHz, avoid the `hq` profile.
- Bitrate is calculated per stream. Total unicast bitrate = bitrate x number of destinations. Keep the total below 24 Mbps.

## Multiple destinations and broadcast

- TX can send to multiple unicast destinations (`--dest` repeated or comma-separated) or to one subnet broadcast address (`--broadcast` + `--broadcast-address`).
- `--dest` and `--broadcast` are mutually exclusive.
- Multi-unicast uses one encode and duplicates the packets; total bitrate grows with the number of destinations.
- Broadcast sends one stream to the subnet broadcast address. Broadcast forwarding by the VDLINK mesh has not been verified; if it fails, use multi-unicast.

## RX behavior

- Listen on `udp://<bind>:<port>`; `--bind 0.0.0.0` is required to receive broadcast.
- Decode H.264, display it, optionally headless, optionally fullscreen.
- Record only on RX, using MP4 stream copy without re-encoding.
- A recording filename without a folder is stored in `ffmpeg/rx/record/` relative to the module root. Paths containing a folder, absolute paths, or a leading `~` are treated as explicit and used as given.
- The record directory can be redirected with `CAMERA_STREAMER_RECORD_DIR`; a relative override path is resolved from the module root.
- Use small buffers for low latency (`--probesize 32`, `--analyzeduration 0`, `--framedflags low_delay`, `--framedrop` on ffplay).

## Relay behavior

- Relay forwards MPEG-TS/UDP datagrams without decoding or re-encoding.
- `--source` is required: only packets from that source IP are forwarded.
- Unicast destinations are restricted to private IPv4 or loopback addresses. `--broadcast` uses `--broadcast-address`.
- Non-MPEG-TS payloads are rejected. Relay prevents loops back to itself.
- The relay program uses the short name `rly` in the `ffmpeg/relay/` folder.

## Tooling

- `tools/udp-test/`: fixed-rate one-way UDP test; 20-byte `VDLT` header, loss calculated from sequence numbers.
- `tools/speedtest/`: throughput test with return telemetry, loss, jitter, and RTT; `speedtest` mode (automatic ramp) and `monitor` mode (fixed rate). The default result directory is `tools/speedtest/result/`; it can be redirected with `CAMERA_STREAMER_RESULT_DIR` (a relative path is resolved from the module root).
- `tools/setup/`: configures static IP addresses, clears gateway and DNS, and optionally creates rules in the `VDLINK` firewall group.
- `tools/firewall/`: firewall diagnosis documentation; diagnostic tools may be added later.

## Verification

- TX and RX from different engines must be able to receive each other's streams.
- Loopback on `127.0.0.1` must produce an RX fps above 20 for every profile.
- `ffprobe` on a recording must report `h264` at the resolution of the selected profile.

## Troubleshooting

| Symptom | Check |
|---|---|
| RX shows no video | Stream codec/format, port, `--bind`, firewall |
| Video appears late | `--probesize` and `--analyzeduration` values |
| Recording is corrupt | Stop RX with Ctrl+C so the MP4 is finalized |
| Broadcast is not received | Try multi-unicast; mesh broadcast forwarding has not been verified |
