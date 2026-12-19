# Stream contract

This document defines the stream format that every engine (`ffmpeg/` and `gstreamer/`) must follow. A TX from any engine must be receivable by an RX from any engine.

## Stream format

| Item | Required value |
|---|---|
| Codec | H.264, pixel format `yuv420p` |
| Audio | None |
| B-frames | None (`-bf 0`, `tune=zerolatency`) |
| Container | MPEG-TS |
| Transport | UDP, `pkt_size=1316` |
| Default destination port | `1234` |
| Keyframe | Every 1 second; GOP = fps unless overridden |
| Encoding | `libx264`, `preset=veryfast`, `sc_threshold=0` |
| Stream map | Video only (`-map 0:v:0`) |

## Profiles

| Profile | Resolution | FPS | Bitrate | GOP |
|---|---|---|---|---|
| `lowlatency` (default) | 1280x720 | 30 | 3 Mbps | 30 |
| `hq` | 1920x1080 | 30 | 8 Mbps | 30 |
| `lr` | 640x360 | 30 | 1 Mbps | 30 |

- `--bitrate` (kbps) overrides the profile bitrate; `0` follows the profile.
- `--gop` overrides the default GOP; `0` follows fps.
- If the module channel bandwidth is 5 MHz, avoid `hq`.
- Total unicast bitrate = bitrate x number of destinations. Keep the total below 24 Mbps.

## Rules

- TX sends to one or more unicast destinations (`--dest`) or one subnet broadcast address (`--broadcast` + `--broadcast-address`); the two modes cannot be combined.
- Multi-unicast uses one encode and duplicates packets, so total bitrate grows with the number of destinations.
- Broadcast forwarding by the VDLINK mesh has not been verified; if it fails, use multi-unicast.
- RX listens on UDP, decodes H.264, and optionally displays, runs headless, or records MP4 with stream copy (no re-encode).
- A recording filename without a folder is stored in `ffmpeg/rx/record/`; explicit paths are used as given. `CAMERA_STREAMER_RECORD_DIR` can redirect the record directory.
- Relay forwards MPEG-TS/UDP datagrams unchanged, requires `--source`, rejects non-MPEG-TS payloads, and prevents loops. Unicast destinations are restricted to private IPv4 or loopback addresses.

## Acceptance

- TX and RX from different engines must interoperate.
- Loopback on `127.0.0.1` must produce an RX fps above 20 for every profile.
- `ffprobe` on a recording must report `h264` at the selected profile resolution.
- Relay must forward a stream without decoding or re-encoding.
