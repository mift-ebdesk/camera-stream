# STREAM CONTRACT (v2)

This document defines the stream format and control protocol that every
engine (`src/camstream/engines/*`) must follow. A TX from any engine must be
receivable by an RX from any engine.

**v2 changes vs v1** (v1 preserved verbatim in the appendix below): the
deterministic port map, the control protocol with an advertised port map and
read-only viewers, the generic source model (`v4l2 | rtp | test`), and the
`CAMSTREAM_*` environment prefix.

## Stream format

| Item | Required value |
|---|---|
| Codec | H.264, pixel format `yuv420p` |
| Audio | None |
| B-frames | None (`-bf 0`, `tune=zerolatency`) |
| Container | MPEG-TS |
| Transport | UDP, `pkt_size=1316` (7 x 188) |
| Default media base port | `1234` |
| Default control port | `1236` |
| Keyframe | Every 1 second; GOP = fps unless overridden |
| Encoding | `libx264`/`x264enc`, `preset=veryfast`, `sc_threshold=0`; Jetson NVMM variant: `nvv4l2h264enc` (untested on real Jetson until a matrix cell says otherwise) |
| Stream map | Video only (`-map 0:v:0`) |

## Profiles

Each camera is described by one JSON file in `config/cameras/<NAME>.json`
(legacy `templates/camera/*.json` files remain compatible, schema_version 1).
TX accepts `--camera NAME` (a camera profile name, a numeric device index, or
a literal device path) and `--profile NAME` (defaults to the JSON
`default_profile`).

| Profile | Resolution | FPS | Bitrate | GOP |
|---|---|---|---|---|
| `lr` | 640x360, capture 640x480 | 30 | 1 Mbps | fps |
| `hd` (built-in default) | 1280x720 | 30 | 3 Mbps | fps |
| `max` | camera capability, highest resolution | highest FPS at that resolution | estimated | fps |
| `custom` | user-defined | user-defined | user-defined | fps |

- Without a camera JSON, TX provides built-in `lr` and `hd` only; `max` and
  `custom` require a camera profile JSON.
- `--bitrate` (kbps) overrides the profile bitrate; `0` follows the profile.
- `--gop` overrides the default GOP; `0` follows fps.
- Total unicast bitrate = bitrate x number of destinations; the CLI warns
  above `link.max_mbps` (default 24 Mbps — any transparent link budget).

## Source model (v2)

Sources are generic instances; no robot or device name is hard-coded.

| Type | Meaning |
|---|---|
| `v4l2` | local camera capture + encode (profile from `config/cameras/*.json`) |
| `rtp` | RTP/H.264 ingress, passthrough without decode (e.g. the Unitree Go2 front camera multicast — configured as a plain `rtp` instance, not a special case) |
| `test` | synthetic source for hardware-free verification |

`go2` in examples is an `rtp` instance (multicast `230.1.1.1:1720`), never a
code symbol.

## Port map (v2)

Every source's media port is deterministic:

```text
media_port(source) = media_base + stable_index(source_id)
stable_index       = position of the source id in the sorted set of ids
```

Example with `media_base = 1234` and ids `{thermal, go2, t1}` — sorted:
`go2, t1, thermal`:

```text
go2=1234, t1=1235, thermal=1236
```

- Deterministic: static deployments (`--no-control` TX + `--listen` RX)
  compute the same map on both sides without negotiation.
- Advertised: interactive deployments get the same map in the control
  channel's `ready` and `status` events.
- Explicit overrides (`--source-port ID=PORT`) win; collisions are an error.

## Control protocol v2

TCP, one UTF-8 JSON object per line.

```jsonc
// RX -> TX
{"cmd":"hello","token":"..."}          // required first when TX uses --token
{"cmd":"select","sources":["go2"]}     // controller only
{"cmd":"stop"}                         // controller only
{"cmd":"status"}
{"cmd":"ping"}

// TX -> RX
{"event":"ready","sources":["go2","thermal"],"state":"idle","ports":{"go2":1234,"thermal":1235}}
{"event":"status","state":"streaming","active":["go2"],"ports":{...},"per_source":{"go2":"streaming"}}
{"event":"pong"}
{"event":"error","code":"...","message":"...","source":"optional"}
```

Error codes: `busy`, `unauthorized`, `source_unavailable`, `source_error`,
`bad_command`.

Behaviour:

- On connect TX sends `ready` including the advertised port map. If TX uses a
  token, commands other than `hello` answer `unauthorized`; a wrong token
  answers `unauthorized` and closes.
- **One exclusive controller + read-only viewers**: the first authenticated
  connection to issue `select`/`stop` becomes the controller; additional
  connections stay connected as viewers (`status`/`ping` only, `select`/`stop`
  answer `busy`). This replaces v1's connect-and-close `busy`.
- `select` starts newly requested sources and stops unrequested active ones
  with controlled NULL shutdown. Unknown ids answer `source_unavailable`; a
  failing source answers `source_error` (via the status event's
  `last_error` and `per_source`) while other requested sources still start.
- Per-source status: `idle | starting | streaming | error`. Top-level state
  is `idle` when nothing is streaming, otherwise `streaming`.
- On controller disconnect with active sources, TX waits `--idle-timeout`
  seconds (default 5) then stops all sources; a new controller cancels the
  timer.
- Static modes bypass the channel entirely: `--no-control` TX streams
  immediately; `--listen` RX uses the deterministic port map without TCP.

## Rules

- TX sends to one or more unicast destinations (`--dest`) or one subnet
  broadcast address (`--broadcast` + `--broadcast-address`); the two modes
  cannot be combined.
- Multi-unicast uses **one encode** and duplicates packets (ffmpeg: tee
  muxer; gstreamer: `tee`), so total bitrate grows with the number of
  destinations.
- Broadcast forwarding by the VDLINK mesh has not been verified; if it
  fails, use multi-unicast.
- RX listens on UDP, decodes H.264, and optionally displays, runs headless,
  or records MP4 with stream copy (no re-encode).
- Recording filenames without a folder go to the record directory
  (`CAMSTREAM_RECORD_DIR` or `--record-dir`, default `record/`).
- Relay forwards MPEG-TS/UDP datagrams unchanged, requires `--source`,
  rejects non-MPEG-TS payloads, prevents loops, and restricts unicast
  destinations to private IPv4 or loopback addresses.
- Environment prefix is `CAMSTREAM_*` (the legacy `CAMERA_STREAMER_*` prefix
  is retired with v1).

## Acceptance

- TX and RX from different engines must interoperate (loopback integration
  tests cover gst->gst, gst->ffmpeg, ffmpeg->gst, ffmpeg->ffmpeg).
- Loopback on `127.0.0.1` must produce an RX fps above 20 for every profile.
- `ffprobe` on a recording must report `h264` at the selected profile
  resolution.
- Relay must forward a stream without decoding or re-encoding, and must drop
  non-MPEG-TS payloads and echo loops.
- The port-map example above must equal the implementation
  (`tests/test_contract_doc.py` asserts doc vs `contract.media_ports`).

---

## Appendix — v1 contract (superseded, kept verbatim for reference)

This document defines the stream format that every engine (`ffmpeg/` and
`gstreamer/`) must follow. A TX from any engine must be receivable by an RX
from any engine.

### Stream format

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

### Profiles (v1)

Each camera is described by one JSON file in `templates/camera/<NAME>.json`.
TX accepts `--camera NAME` and `--profile NAME` (defaults to the JSON
`default_profile`).

| Profile | Resolution | FPS | Bitrate | GOP |
|---|---|---|---|---|
| `lr` | 640x360, capture 640x480 | 30 | 1 Mbps | fps |
| `hd` (built-in default) | 1280x720 | 30 | 3 Mbps | fps |
| `max` | camera capability | highest FPS | estimated | fps |
| `custom` | user-defined | user-defined | user-defined | fps |

- Without a camera JSON, TX provides built-in `lr` and `hd` only.
- `--bitrate` (kbps) overrides the profile bitrate; `0` follows the profile.
- `--gop` overrides the default GOP; `0` follows fps.
- `max` is generated from probed camera capabilities; warning above 24 Mbps.
- If the module channel bandwidth is 5 MHz, avoid profiles exceeding usable
  throughput.
- Total unicast bitrate = bitrate x number of destinations (< 24 Mbps).

### Rules (v1)

- TX sends to one or more unicast destinations (`--dest`) or one subnet
  broadcast address (`--broadcast` + `--broadcast-address`); mutually
  exclusive.
- Multi-unicast uses one encode and duplicates packets.
- Broadcast forwarding by the VDLINK mesh unverified; use multi-unicast.
- RX listens on UDP, decodes H.264, optionally displays, runs headless, or
  records MP4 with stream copy (no re-encode).
- v1 recording dir: `ffmpeg/rx/record/`; `CAMERA_STREAMER_RECORD_DIR`
  override.
- Relay forwards MPEG-TS/UDP datagrams unchanged, requires `--source`,
  rejects non-MPEG-TS payloads, prevents loops; unicast destinations
  restricted to private IPv4 or loopback.

### Acceptance (v1)

- TX and RX from different engines must interoperate.
- Loopback on `127.0.0.1` must produce an RX fps above 20 for every profile.
- `ffprobe` on a recording must report `h264` at the selected profile
  resolution.
- Relay must forward a stream without decoding or re-encoding.
