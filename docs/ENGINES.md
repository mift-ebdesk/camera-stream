# ENGINES

How each engine implements the wire contract ([CONTRACT.md](CONTRACT.md)).
Shared behavior (config, credentials, control channel, relay, statistics)
lives outside engines. Frames never enter Python — engines do the media
work, Python supervises.

See also: [CLI.md](CLI.md) (flags) · [ROLES.md](ROLES.md) (usage).

## GStreamer (primary engine)

Selected with `--engine gst`; `--engine auto` prefers it when PyGObject +
GStreamer are importable. Pipelines are built as launch strings and
supervised by polling handles (no GLib MainLoop).

### Contract tail — one helper

Every TX pipeline ends in (`engines/gstreamer/gstcommon.contract_tail`):

```text
mpegtsmux alignment=7 ! udpsink host=IP port=PORT sync=false
```

`alignment=7` produces 7 x 188 = 1316-byte TS datagrams (the wire format).
Multi-destination uses one encode feeding a `tee`:

```text
mpegtsmux alignment=7 ! tee name=t
  t. ! queue ! udpsink host=A port=P sync=false
  t. ! queue ! udpsink host=B port=P sync=false
```

### TX source pipelines

#### test (and `--fake-sources`)

```text
videotestsrc is-live=true
  ! video/x-raw,width=W,height=H,framerate=F/1
  ! videoconvert
  ! x264enc tune=zerolatency speed-preset=veryfast bframes=0 key-int-max=GOP bitrate=KBPS
  ! video/x-h264,stream-format=byte-stream,alignment=au
  ! h264parse config-interval=1
  ! <contract tail>
```

#### v4l2 — software encode (verified path)

```text
v4l2src device=DEVICE
  ! video/x-raw,width=CW,height=CH,framerate=F/1
  ! videoconvert ! videoscale
  ! video/x-raw,width=OW,height=OH,format=I420
  ! x264enc tune=zerolatency speed-preset=veryfast bframes=0 key-int-max=GOP bitrate=KBPS
  ! video/x-h264,stream-format=byte-stream,alignment=au
  ! h264parse config-interval=1
  ! <contract tail>
```

#### v4l2 — NVMM hardware encode (untested on real hardware)

`--encoder auto` picks this when `nvvidconv` + `nvv4l2h264enc` exist:

```text
... ! video/x-raw,format=I420
  ! nvvidconv ! video/x-raw(memory:NVMM),format=NV12
  ! nvv4l2h264enc bitrate=BITS_S iframeinterval=GOP insert-sps-pps=true enable-max-performance=true
  ! h264parse config-interval=1
  ! <contract tail>
```

`nvv4l2h264enc` bitrate is **bits/s** (x264enc is kbps). Verified **absent**
on JetPack 6.2 (L4T r36.4.7, `nvidia-l4t-gstreamer` only — no DeepStream,
2026-12-22): `--encoder auto` falls back to x264enc there, and `camstream
doctor` says so. This path has never run on real Jetson hardware.

#### rtp — passthrough (no decode, no re-encode)

```text
udpsrc address=GROUP port=PORT [multicast-iface=IFACE] buffer-size=524288
  ! application/x-rtp,media=video,clock-rate=90000,encoding-name=H264,payload=96
  ! rtpjitterbuffer latency=MS drop-on-latency=true
  ! rtph264depay
  ! h264parse config-interval=1
  ! <contract tail>
```

### Publisher timing facts (probe on Jetson, 2026-12-22)

Measured on real hardware — receive + record over `rtp`:

| Fact | Value |
|---|---|
| Actual frame rate | ~14.3 fps (SPS declares 30 — nominal) |
| GOP | 30 frames ≈ 2.1 s wall-clock |
| B-frames | none |
| Bitrate | ~2 Mbps |
| `latency` 10 vs 200 ms | identical — no frames dropped |

Implications: the GCS displays ~14 fps; a mid-stream join waits up to ~2.1 s
for the first keyframe. Passthrough remains the right design (no re-encode).
`reuse` on the `udpsrc` is deferred — needed only to coexist with a ROS-side
consumer of the same multicast group (go2_gstreamer).

### RX pipelines (one output mode per source)

```text
udpsrc [address=BIND] port=PORT buffer-size=524288
  caps="video/mpegts,systemstream=true"
  ! tsdemux ! h264parse config-interval=1
```

| Mode | Tail |
|---|---|
| display | `! decodebin ! videoconvert ! autovideosink sync=false` |
| headless | `! fakesink` (pad-probe counted) |
| record | `! mp4mux ! filesink location=PATH` (stream copy) |

Combined display+record from one bind is provided by the ffmpeg engine.

### Supervision

`GstSourceHandle` pops `ERROR`/`EOS` bus messages every 0.5 s and counts
buffers with a `BUFFER` pad probe on the named `h264parse`. Stop is
`set_state(NULL)`. PyGObject requires enums — probe masks are
`Gst.PadProbeType.BUFFER` and probes return `Gst.PadProbeReturn.OK`.

## ffmpeg (fallback engine)

Subprocess engine: ffmpeg does the media work, Python only supervises. On
Windows this is the realistic engine (PyGObject/GStreamer is not installed
there); `--engine auto` falls back to it.

### Sources

| Source | Support | Notes |
|---|---|---|
| `v4l2` | yes | capture size/framerate from the camera profile |
| `test` / `--fake-sources` | yes | `testsrc2` via lavfi; `hd` defaults unless a profile resolved |
| `rtp` | no | requires the gstreamer engine (`--engine gst`) |

### TX

One process per source; a single encode feeds N destinations through the
tee muxer (contract: one encode, duplicated packets).

```text
ffmpeg -progress pipe:1
  -f v4l2 -video_size WxH -framerate F -i DEVICE
  -map 0:v:0 -an
  -c:v libx264 -preset veryfast -tune zerolatency -bf 0 -sc_threshold 0
  -pix_fmt yuv420p -g GOP -b:v KBPSk -maxrate KBPSk -bufsize 2xKBPSk
  -f mpegts -muxdelay 0 udp://DEST:PORT?pkt_size=1316
```

- Multi-destination: `-f tee "[f=mpegts:onfail=ignore]udp://A|..."`.
- Broadcast: `udp://ADDR:PORT?pkt_size=1316&broadcast=1`.

### RX

One process per source, one UDP bind, any combination of outputs:

```text
ffmpeg -progress pipe:1
  -i "udp://BIND:PORT?buffer_size=262144&timeout=2000000&reuse=1"
  -map 0:v:0 -c copy -f mp4 RECORD.mp4      # record: stream copy
  -map 0:v:0 -f sdl "camstream: SOURCE"     # display: decoded inside ffmpeg
```

Headless without recording discards via `-f null -`. Recordings always pass
`-y` and the engine's stdin is `/dev/null`.

### Socket and signal rules (do not regress)

1. UDP inputs always set `timeout=2000000`: a receiver blocked in `recvfrom`
   without a socket timeout never consults the interrupt callback, and
   SIGINT shutdown hangs forever.
2. When the upstream stops, the read timeout fires, ffmpeg writes the
   trailer and exits — the run loop reports this as a clean end of stream,
   not a failure.

### Stop semantics

`stop()` sends SIGINT (graceful; muxers finalize), then SIGKILL after a
grace period. ffmpeg may exit 255 on a signal-terminated run; that counts as
a graceful stop. A crash before any stop request stays `failed` — the two
verdicts never mix.
