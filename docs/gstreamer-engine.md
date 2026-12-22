# GStreamer engine

Primary engine: the Jetson NVMM hardware encode path, RTP/H.264 passthrough
sources, and the interactive control channel live here. Selected with
`--engine gst`; `--engine auto` prefers it when PyGObject + GStreamer are
importable.

Pipelines are built as launch strings and supervised by polling handles (no
GLib MainLoop). Frames never enter Python.

See also: [CONTRACT.md](CONTRACT.md) (wire format) ·
[ffmpeg-engine.md](ffmpeg-engine.md) (fallback engine).

## Contract tail — one helper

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

## TX source pipelines

### test (and `--fake-sources`)

```text
videotestsrc is-live=true
  ! video/x-raw,width=W,height=H,framerate=F/1
  ! videoconvert
  ! x264enc tune=zerolatency speed-preset=veryfast bframes=0 key-int-max=GOP bitrate=KBPS
  ! video/x-h264,stream-format=byte-stream,alignment=au
  ! h264parse config-interval=1
  ! <contract tail>
```

### v4l2 — software encode (verified path)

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

### v4l2 — NVMM hardware encode (untested on real hardware)

`--encoder auto` picks this when `nvvidconv` + `nvv4l2h264enc` exist:

```text
... ! video/x-raw,format=I420
  ! nvvidconv ! video/x-raw(memory:NVMM),format=NV12
  ! nvv4l2h264enc bitrate=BITS_S iframeinterval=GOP insert-sps-pps=true enable-max-performance=true
  ! h264parse config-interval=1
  ! <contract tail>
```

`nvv4l2h264enc` bitrate is **bits/s** (x264enc is kbps). This path has never
run on real Jetson hardware — `camstream doctor` reminds you.

### rtp — passthrough (no decode, no re-encode)

```text
udpsrc address=GROUP port=PORT [multicast-iface=IFACE] buffer-size=524288
  ! application/x-rtp,media=video,clock-rate=90000,encoding-name=H264,payload=96
  ! rtpjitterbuffer latency=MS drop-on-latency=true
  ! rtph264depay
  ! h264parse config-interval=1
  ! <contract tail>
```

## RX pipelines (one output mode per source)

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

## Supervision

`GstSourceHandle` pops `ERROR`/`EOS` bus messages every 0.5 s and counts
buffers with a `BUFFER` pad probe on the named `h264parse`. Stop is
`set_state(NULL)`. PyGObject requires enums — probe masks are
`Gst.PadProbeType.BUFFER` and probes return `Gst.PadProbeReturn.OK`.

See also: [CONTRACT.md](CONTRACT.md) · [ffmpeg-engine.md](ffmpeg-engine.md) ·
[cli.md](cli.md).
