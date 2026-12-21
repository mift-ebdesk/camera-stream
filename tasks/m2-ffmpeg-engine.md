# M2 — ffmpeg engine (behavior baseline)

Goal: real streaming works end-to-end on the new package using the ffmpeg
engine as subprocesses only. This milestone reproduces the *tested* legacy
behavior without PyAV anywhere, and delivers relay. It becomes the reference
implementation the gstreamer engine interops against in M3.

## Checklist

### Engine interface + supervision

- [ ] `engines/base.py`: `Engine` protocol (`build_tx`, `build_rx`), `Handle`
      (start/stop/status/events), documented lifetime rules.
- [ ] `runtime/`: process supervision (spawn, stderr capture, exit codes,
      restart policy = none), stats parser for ffmpeg `progress`/stderr
      (`fps=`, `bitrate=`), logging, error -> hint mapping foundation.

### TX builder (subprocess argv only)

- [ ] `engines/ffmpeg/tx.py`: argv builders per source type:
      - `test`: `-f lavfi -i testsrc2=size=...:rate=...`
      - `v4l2`: capture per camera profile -> `libx264` `preset=veryfast`
        `tune=zerolatency` `bf=0` `sc_threshold=0`, keyframe=gop,
        `yuv420p`, `-map 0:v:0`
      - `rtp`: mark unsupported on this engine (hard error + doctor hint:
        "use --engine gst"); documented honestly.
      - contract tail: `-f mpegts -muxdelay 0` pkt 1316 -> `udp://dest:port`.
- [ ] Multi-unicast: one encode, N outputs (split at ffmpeg level) or one
      process per destination — decide by measuring stderr stats, document
      the choice.
- [ ] `--broadcast` mode; mutually exclusive with `--dest` (contract rule).

### RX builder

- [ ] `engines/ffmpeg/rx.py`: **one** ffmpeg process per source resolving the
      legacy display+record port conflict:
      `-i udp://bind:port -map 0:v -c copy -f mp4 rec.mp4 -map 0:v -f sdl
      "title"` (single bind; decode happens inside ffmpeg for the display
      branch only). Headless = record or `-f null -`. Modes: display default,
      `--headless`, `--record [TEMPLATE]` with `{source}` substitution.
- [ ] Record dir: `CAMSTREAM_RECORD_DIR` / `--record-dir` (env prefix change
      documented).

### Relay (engine-free)

- [ ] `runtime/relay.py`: socket forwarder — bind/source required, N dests,
      MPEG-TS validation (TS sync byte at 188-byte boundaries), loop
      prevention, destinations restricted to private/loopback IPv4, optional
      `--preview` copy to a local port for ffplay.
- [ ] Integration test: forward fake TS datagrams; assert non-TS payload
      rejected and loop detected.

### Loopback verification (the gate)

- [ ] pytest integration: `camstream tx --source test:t1 --no-control --dest
      127.0.0.1` + `camstream rx --listen --source t1 --record` -> recording
      exists, `ffprobe` reports h264 at profile resolution, measured fps > 20
      for `lr` and `hd`.
- [ ] Cross-check vs legacy: new TX -> legacy `ffmpeg/rx` record plays; legacy
      TX -> new RX receives (transition confidence only).
- [ ] `--dry-run` output matches the actual spawned argv exactly (test
      asserts equality).

## Acceptance

- [ ] All loopback checks green with commands recorded here.
- [ ] `grep -r "import av\|import cv2" src/` returns nothing (P2 hold).
- [ ] Legacy-flag parity list verified: `--camera`, `--profile`, `--bitrate`,
      `--gop`, `--dest`, `--broadcast`, `--record`, `--preview`.
- [ ] Docs stub: `docs/ffmpeg-engine.md` notes the rtp-source limitation and
      the single-bind display+record design.
