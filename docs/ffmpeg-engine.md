# ffmpeg engine

Subprocess engine: ffmpeg does the media work, Python only supervises (no
PyAV, no per-frame Python). Selected with `--engine ffmpeg`; on Windows this
is the realistic engine (PyGObject/GStreamer is not installed there).

See also: [CONTRACT.md](CONTRACT.md) (wire format) ·
[gstreamer-engine.md](gstreamer-engine.md) (primary engine).

## Sources

| Source | Support | Notes |
|---|---|---|
| `v4l2` | yes | capture size/framerate from the camera profile |
| `test` / `--fake-sources` | yes | `testsrc2` via lavfi; encodes with built-in `hd` defaults unless a profile resolved |
| `rtp` | no | RTP/H.264 passthrough requires the gstreamer engine (`--engine gst`) |

## TX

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

- Multi-destination: `-f tee "[f=mpegts:onfail=ignore]udp://A|..."` — one
  encode, per-destination isolation traded for a single stats stream.
- Broadcast: `udp://ADDR:PORT?pkt_size=1316&broadcast=1`.

## RX

One process per source, one UDP bind, any combination of outputs:

```text
ffmpeg -progress pipe:1
  -i "udp://BIND:PORT?buffer_size=262144&timeout=2000000&reuse=1"
  -map 0:v:0 -c copy -f mp4 RECORD.mp4      # record: stream copy
  -map 0:v:0 -f sdl "camstream: SOURCE"     # display: decoded inside ffmpeg
```

Headless without recording discards via `-f null -`. Recordings always pass
`-y` (no interactive prompts from a supervised process) and the engine's
stdin is `/dev/null`.

## Socket and signal rules (do not regress)

1. UDP inputs always set `timeout=2000000`: a receiver blocked in `recvfrom`
   without a socket timeout never consults the interrupt callback, and
   SIGINT shutdown hangs forever.
2. When the upstream stops, the read timeout fires, ffmpeg writes the
   trailer and exits — the run loop reports this as a clean end of stream,
   not a failure.

## Stop semantics

`stop()` sends SIGINT (graceful; muxers finalize), then SIGKILL after a
grace period. ffmpeg may exit 255 on a signal-terminated run; that counts as
a graceful stop. A crash before any stop request stays `failed` — the two
verdicts never mix.

See also: [CONTRACT.md](CONTRACT.md) · [gstreamer-engine.md](gstreamer-engine.md) ·
[cli.md](cli.md) (flags).
