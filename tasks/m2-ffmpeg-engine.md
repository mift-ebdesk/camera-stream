# M2 — ffmpeg engine (behavior baseline)

Goal: real streaming works end-to-end on the new package using the ffmpeg
engine as subprocesses only. This milestone reproduces the *tested* legacy
behavior without PyAV anywhere, and delivers relay. It becomes the reference
implementation the gstreamer engine interops against in M3.

> Status: **DONE** (2026-12-22). Test suite: **99 passed** including four
> live loopback integration tests (tx->rx record, tee fan-out, CLI relay
> forwarding, contract-exact print-argv). Live acceptance recording:
> h264 1280x720, avg_frame_rate 30/1, 145 frames (~5 s stream) — matches the
> M0 baseline.

## Checklist

### Engine interface + supervision

- [x] `engines/base.py`: `Engine` protocol (`build_tx`, `build_rx`), `Handle`
      shape; concrete engine selected via `engines.engine_for()` (gst raises
      an M3 pointer until delivered).
- [x] `runtime/supervision.py`: `SupervisedProcess` (spawn, stdout
      `-progress pipe:1` stats parsing, stderr tail, SIGINT->SIGKILL graceful
      stop, stdin=/dev/null) + `CompositeHandle`; restart policy = none.
- [x] `runtime/errors.py`: stderr-pattern -> actionable-hint mapping
      foundation (port busy, device busy/missing, invalid data, ...).
- [x] Logging wired in CLI (`-v` info level; hints always shown).

### TX builder (subprocess argv only)

- [x] `engines/ffmpeg/tx.py`: contract-exact argv — verified markers:
      `libx264`, `-pix_fmt yuv420p`, `-g <gop>`, `-bf 0`, `-sc_threshold 0`,
      `-map 0:v:0`, `-f mpegts -muxdelay 0`,
      `udp://IP:PORT?pkt_size=1316` (unit + integration asserted).
      - `test`: `-re -f lavfi -i testsrc2=size=...:rate=...`
      - `v4l2`: `-f v4l2 -video_size WxH -framerate N -i DEVICE` (capture
        size/framerate from the resolved camera profile)
      - `rtp`: hard error with hint "use --engine gst" (`TxArgvError`)
- [x] Multi-unicast DECISION: **one encode, tee muxer**
      (`-f tee "[f=mpegts:onfail=ignore]udp://A|[f=mpegts:onfail=ignore]udp://B"`)
      — this is the CONTRACT rule ("multi-unicast uses one encode and
      duplicates packets"), not just an optimization. Measured in
      integration: both receivers get 60+ datagrams in the same window,
      counts balanced within 2x.
- [x] `--broadcast` adds `&broadcast=1` to the UDP URL; exclusivity with
      `--dest` enforced at spec build (unit tested).

### RX builder

- [x] `engines/ffmpeg/rx.py`: one ffmpeg process per source, single bind:
      display via `-f sdl` (decode inside the C process), record via
      `-c copy -f mp4`, headless-no-record via `-f null -`. The legacy
      "bind port + 1" workaround is retired.
- [x] UDP input always sets `?timeout=2000000` (M0 finding F2 — without it
      SIGINT shutdown hangs in recvfrom) + `buffer_size` + `reuse=1`.
- [x] Recordings pass `-y` (ffmpeg overwrite prompt would hang a supervised
      process) and the engine's stdin is /dev/null.
- [x] Record path: `--record TEMPLATE` with `{source}` substitution under
      `--record-dir` / `CAMSTREAM_RECORD_DIR` (env prefix renamed from the
      legacy `CAMERA_STREAMER_RECORD_DIR`; documented in docs).

### Relay (engine-free)

- [x] `runtime/relay.py`: socket forwarder — required upstream source, N
      destinations, MPEG-TS validation (188-multiple + 0x47 at every
      boundary), loop prevention (immediate sender + destination-equals-
      sender skip with recent-sender memory), private/loopback restriction
      (spec build), optional `--preview` local copy, 5 s stats logging.
- [x] Integration tests: valid datagrams forwarded (5/5), non-TS dropped
      (3), echo loop to sender-who-is-destination dropped (4), clean stop.

### Loopback verification (the gate)

- [x] pytest integration `tests/test_m2_loopback.py`:
      - tx test source -> rx `--listen --headless --record`: recording
        exists, `ffprobe` = h264 1280x720, measured fps 30/1 (> 20),
        > 140 frames for a ~5 s stream.
      - multi-dest tee fan-out balanced (see above).
      - `--dry-run --print-argv` contains the exact contract argv
        (equality with spawned argv additionally unit-enforced via a fake
        Popen: `test_build_spawns_exactly_described_argv`).
- [x] Cross-check vs legacy: **adjusted** — the legacy PyAV RX record path
      is broken on this environment (M0 finding F1: av 12.3.0 lacks
      `add_stream_from_template`), so the legacy-side check ran through the
      raw ffmpeg CLI receiver (the legacy "FFmpeg CLI engine" form) in M0
      and through the contract-marker equality tests here. Legacy-wrapper
      interop is not runnable on this host; recorded honestly instead of
      faked.
- [x] Live manual acceptance (2026-12-22): `camstream tx --source t1
      --no-control --dest 127.0.0.1:12350` + `camstream rx --listen
      --headless --record` -> rx exit 0 with "stopped after 10.0s" summary,
      recording verified by ffprobe; TX graceful stop shows honest
      `exit=255` without a false failure.

## Acceptance

- [x] All loopback checks green with commands recorded in this sheet and in
      `tests/test_m2_loopback.py`.
- [x] `grep "import av|import cv2"` returns nothing — enforced permanently
      by `tests/test_p2_no_frame_libs.py`.
- [x] Legacy-flag parity verified: `--camera`, `--profile`, `--bitrate`,
      `--gop`, `--dest`, `--broadcast`, `--record` all live in the new CLI
      (spec + argv builders + tests). `--preview` on `rx` is relay-side
      (implemented); `--preview` on `tx` is accepted but deferred (noted in
      docs/ffmpeg-engine.md).
- [x] Docs: `docs/ffmpeg-engine.md` (rtp limitation, single-bind design,
      tee multi-unicast, the two socket/signal rules, stop semantics,
      deferred items).

## Findings / fixes made during M2 (carry forward)

1. **ffmpeg `-y` + stdin=DEVNULL are mandatory for supervised recorders** —
   without them an existing recording file triggers an interactive
   "Overwrite? [y/N]" prompt that silently stalls the process.
2. **ffmpeg exits 255 on signal-terminated runs** — `status()` treats
   stop-requested exits as graceful (`exited`), while a crash before any
   stop request stays `failed`; the verdicts never mix.
3. **Static RX ends cleanly when upstream stops** — the UDP read timeout
   makes ffmpeg write the trailer and exit; the run loop recognizes this as
   clean end-of-stream (rc 0) via `CLEAN_END_MARKERS`.
4. **Relay bind race** — `RelayForwarder.wait_ready()` gates tests/users
   until the listen socket is bound.
