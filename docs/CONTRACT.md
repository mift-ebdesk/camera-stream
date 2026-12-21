# STREAM CONTRACT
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

Each camera is described by one JSON file in `templates/camera/<NAME>.json`. TX accepts `--camera NAME` (a camera profile name, a numeric device index, or a literal device name/path) and `--profile NAME` (defaults to the JSON `default_profile`).

| Profile | Resolution | FPS | Bitrate | GOP |
|---|---|---|---|---|
| `lr` | 640x360, capture 640x480 | 30 | 1 Mbps | fps |
| `hd` (built-in default) | 1280x720 | 30 | 3 Mbps | fps |
| `max` | camera capability, highest resolution | highest FPS at that resolution | estimated | fps |
| `custom` | user-defined | user-defined | user-defined | fps |

- Without a camera JSON, TX provides built-in `lr` and `hd` only; `max` and `custom` require a camera profile JSON.
- With a camera JSON, `default_profile` selects the default profile; additional profile names are allowed.
- `--bitrate` (kbps) overrides the profile bitrate; `0` follows the profile.
- `--gop` overrides the default GOP; `0` follows fps.
- `max` is generated from probed camera capabilities. Its estimated bitrate warns when it exceeds 24 Mbps.
- If the module channel bandwidth is 5 MHz, avoid profiles that exceed the usable throughput, such as `max`.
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
