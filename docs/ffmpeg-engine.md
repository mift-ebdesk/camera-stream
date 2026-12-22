# ffmpeg engine (v2)

The ffmpeg engine is the v2 **behavior baseline**: it reproduces the tested
legacy ffmpeg-engine semantics using subprocesses only. Python never touches
video frames (ARCHITECTURE P2) — it builds argv, supervises processes and
parses progress.

Selected with `--engine ffmpeg`; `--engine auto` prefers GStreamer (M3) and
falls back to ffmpeg.

## Contract parity

The TX argv carries the exact legacy contract markers, enforced by unit and
integration tests (`tests/test_ffmpeg_argv.py`, `tests/test_m2_loopback.py`):

```text
-c:v libx264 -preset veryfast -tune zerolatency -bf 0 -sc_threshold 0
-pix_fmt yuv420p -g <gop> -b:v <kbps>k -maxrate <kbps>k -bufsize <2x>k
-map 0:v:0 -an -f mpegts -muxdelay 0 udp://IP:PORT?pkt_size=1316
```

Broadcast adds `&broadcast=1` to the UDP URL; ffmpeg is launched with
`SO_BROADCAST`-capable defaults on that path.

## Supported sources

| Source | Support | Notes |
|---|---|---|
| `v4l2` | yes | capture size/framerate from the camera profile (`-video_size`, `-framerate`) |
| `test` / `--fake-sources` | yes | `-re -f lavfi -i testsrc2=size=...:rate=...`; encodes with built-in `hd` defaults unless a profile resolved |
| `rtp` | **no** | RTP/H.264 passthrough requires the gstreamer engine — the CLI raises an actionable error suggesting `--engine gst` |

## Multi-destination: one encode, tee muxer

CONTRACT requires "multi-unicast uses one encode and duplicates packets".
With N destinations the engine spawns **one process per source** whose output
is a tee muxer:

```text
-f tee "[f=mpegts:onfail=ignore]udp://A?pkt_size=1316|[f=mpegts:onfail=ignore]udp://B?pkt_size=1316"
```

`onfail=ignore` keeps other destinations alive when one fails. Isolation
trade-off: per-destination stats are shared (per-source stats only); a
future per-destination variant can spawn one process per destination if ever
needed — the builder is the only place that would change.

## RX: single bind, display + record together

Legacy RX ran `ffplay` (display) and `ffmpeg` (record) as two processes,
which forced the documented "bind `port + 1`" workaround. v2 runs **one
process per source** with outputs on the same bind:

```text
-i "udp://BIND:PORT?buffer_size=262144&timeout=2000000&reuse=1"
-map 0:v:0 -c copy -f mp4 RECORD.mp4          # record: stream copy, no re-encode
-map 0:v:0 -f sdl "camstream: SOURCE"         # display: decoded inside ffmpeg
```

Rules: display is the default; `--headless` drops the SDL branch; with no
record and no display the process consumes via `-f null`. Recordings always
pass `-y` (overwrite, no interactive prompt) and the engine's stdin is
`/dev/null`.

## Two hard-won socket/signal rules (do not regress)

1. **UDP input always sets `timeout=2000000`.** Without a socket timeout a
   receiver blocked in `recvfrom` never consults ffmpeg's interrupt callback,
   and SIGINT shutdown hangs forever (found in M0, finding F2).
2. **When the upstream stops, the static RX ends normally.** The UDP read
   timeout fires, ffmpeg writes the trailer and exits; the CLI recognizes
   this as clean end-of-stream (exit 0, "stream ended") rather than a
   failure. A *crash* before any stop request is still reported as `failed`
   with hints (`runtime/errors.py`).

## Stop semantics

`SupervisedProcess.stop()` sends SIGINT (graceful; ffmpeg finalizes muxers),
then SIGKILL after a 3 s grace. ffmpeg may exit 255 on a signal-terminated
run; that counts as a graceful stop (state `exited`) because the stop was
requested. A process that crashed on its own before any stop request stays
`failed` — the two verdicts never mix.

## Deferred

- TX local preview (`--preview` on `tx`): flag accepted, not wired in the
  argv builder yet — arrives with the gstreamer engine's `tee` preview (M3)
  or a second SDL output if needed.
- `rtp` sources (see above) and `--print-port-map`-driven interactive RX
  (M3, control channel).
