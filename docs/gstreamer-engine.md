# GStreamer engine (v2)

The GStreamer engine is the primary engine: the Jetson NVMM hardware path,
RTP/H.264 passthrough sources, and the interactive control channel live
here. Selected with `--engine gst`; `--engine auto` prefers it when
PyGObject + GStreamer are importable.

Pipeline descriptions were ported verbatim from the legacy knowledge base
(`docs/history/gstreamer-v1-plan.md`); supervision is polling-based (no GLib
MainLoop) with pad-probe buffer counters.

## Contract tail — one place only

Every TX pipeline ends in (`engines/gstreamer/gstcommon.contract_tail`):

```text
mpegtsmux alignment=7 ! udpsink host=IP port=PORT sync=false
```

`alignment=7` produces 7 x 188 = 1316-byte TS datagrams, matching the wire
contract. Multi-destination uses one encode feeding a `tee`:

```text
mpegtsmux alignment=7 ! tee name=t t. ! queue ! udpsink host=A port=P sync=false
                        t. ! queue ! udpsink host=B port=P sync=false
```

Broadcast sends to the broadcast address (GStreamer `udpsink` has no
broadcast property — sending to a broadcast host works, verified on
loopback in the legacy plan).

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

### v4l2 (software encode — the verified path)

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

### v4l2 — NVMM hardware encode (Jetson; UNTESTED on real hardware)

Selected by `--encoder auto` when `nvvidconv` + `nvv4l2h264enc` exist, or
forced with `--encoder nvv4l2h264enc`:

```text
v4l2src device=DEVICE
  ! video/x-raw,...
  ! videoconvert ! videoscale ! video/x-raw,format=I420
  ! nvvidconv ! video/x-raw(memory:NVMM),format=NV12
  ! nvv4l2h264enc bitrate=BITS_S iframeinterval=GOP insert-sps-pps=true enable-max-performance=true
  ! h264parse config-interval=1
  ! <contract tail>
```

`nvv4l2h264enc` bitrate is **bits/s** (x264enc is kbps) — the builder
multiplies. This path has never run on real Jetson hardware; the doctor and
the verification matrix both say so explicitly.

### rtp (passthrough — no decode, no re-encode)

The generic `rtp` source (e.g. a Unitree Go2 front camera multicast
configured as instance `go2`):

```text
udpsrc address=GROUP port=PORT [multicast-iface=IFACE] buffer-size=524288
  ! application/x-rtp,media=video,clock-rate=90000,encoding-name=H264,payload=96
  ! rtpjitterbuffer latency=MS drop-on-latency=true
  ! rtph264depay
  ! h264parse config-interval=1
  ! <contract tail>
```

The ffmpeg engine cannot express this source; requesting it there raises an
actionable error pointing at `--engine gst`.

## RX pipelines (one output mode per source)

Input head (caps fixed per the legacy caps fix — `tsdemux` sink caps):

```text
udpsrc [address=BIND] port=PORT buffer-size=524288
  caps="video/mpegts,systemstream=true"
  ! tsdemux ! h264parse config-interval=1
```

| Mode | Tail |
|---|---|
| display | `! decodebin ! videoconvert ! autovideosink sync=false` |
| headless | `! fakesink` (pad-probe counted) |
| record | `! mp4mux ! filesink location=PATH` (stream copy, no re-encode) |

The ffmpeg engine provides the combined display+record single-bind path;
gst RX keeps one mode per pipeline (legacy parity).

## Supervision notes

- `GstSourceHandle` drives each pipeline without a GLib MainLoop: a poll
  thread pops `ERROR`/`EOS` bus messages every 0.5 s and a `BUFFER` pad
  probe (on the named `h264parse`) counts frames for the stats/dashboards.
- Stop is `set_state(NULL)`; a pipeline that hits a bus error reports
  `failed` with the message as its stderr tail (feeding the same
  error-hint path as the ffmpeg engine).
- PyGObject requires enums, not raw ints: probe masks are
  `Gst.PadProbeType.BUFFER` and probes return `Gst.PadProbeReturn.OK`.
