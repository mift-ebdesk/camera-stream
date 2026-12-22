# M3 — gstreamer engine + control protocol v2

Goal: the Jetson-path engine plus the interactive control channel, including
the one wire-contract revision (v2). Executed in two halves (engine first,
control second).

> Status: **DONE** (2026-12-22). Test suite: **129 passed** including
> - gst parse-launch smoke tests (tx test/v4l2/rtp, rx headless/record,
>   multi-dest tee, NVMM string shape, encoder auto rule)
> - control server tests with a dummy engine (ready/advertised map, select
>   lifecycle, viewer roles, auth, unknown sources, idle grace + cancel)
> - CLI-level loopback: interactive select with port-map advertisement
>   (30 fps per source), viewer read-only at protocol level, cross-engine
>   gst->ffmpeg (record verified by ffprobe) and ffmpeg->gst (buffer counts)
> - live manual acceptance: RX connected/select/streamed both fake sources
>   at ~30 fps, clean stop, TX idle

## Half 3a — gstreamer engine

### Builders

- [x] `engines/gstreamer/gstcommon.py`: contract tail in ONE helper —
      `mpegtsmux alignment=7 ! udpsink sync=false` (+ `tee name=t t. ! queue
      ! udpsink` per extra destination; broadcast = udpsink to the broadcast
      address). Also: element availability probe, encoder resolution rule
      (auto -> NVMM when nvvidconv+nvv4l2h264enc exist, else x264enc),
      require-encoder with install hints, `BufferCounter` pad probe.
- [x] TX builders ported verbatim from legacy `gstreamer/PLAN.md`:
      - `v4l2`: caps per profile -> `videoconvert ! videoscale ! I420` ->
        `x264enc tune=zerolatency speed-preset=veryfast bframes=0
        key-int-max bitrate` | NVMM `nvvidconv ! NV12 ! nvv4l2h264enc
        bitrate=<bits/s> iframeinterval insert-sps-pps
        enable-max-performance` -> `h264parse config-interval=1`
      - `rtp` (go2 instance): `udpsrc address port [multicast-iface]
        buffer-size=524288` -> RTP caps 90000/H264/96 -> `rtpjitterbuffer
        latency drop-on-latency` -> `rtph264depay` -> `h264parse`
        (passthrough — asserted: no encoder element in the rtp branch)
      - `test`: `videotestsrc is-live=true` -> encode branch
- [x] `engines/gstreamer/rx.py`: per-source `udpsrc [address] port
      buffer-size` with caps `video/mpegts,systemstream=true` (the legacy
      caps fix) -> `tsdemux` -> `h264parse` -> display (`decodebin !
      videoconvert ! autovideosink sync=false`) | headless (`fakesink`) |
      record (`mp4mux ! filesink`, stream copy). One output mode per source
      pipeline (legacy parity; combined display+record stays on the ffmpeg
      engine).
- [x] `engines/gstreamer/handle.py`: `GstSourceHandle` — polling supervision
      without a GLib MainLoop (bus.pop_filtered ERROR/EOS every 0.5 s),
      pad-probe buffer counter -> frame/fps stats, set_state(NULL) stop.
- [x] Encoder detection via `Gst.ElementFactory.make` probe; missing
      element -> actionable error (hints per encoder).
- [x] Bus error/EOS -> source state `error`/`exited` (surfaced through the
      same status shape as the ffmpeg engine; control events consume it in
      3b).

### Verification 3a

- [x] Legacy verification checklist converted to pytest:
      `tests/test_gst_pipelines.py` (parse-launch smoke, no hardware) and
      `tests/test_m3_loopback.py` (live fake-source flows).
- [x] Cross-engine green: gst TX (test) -> ffmpeg RX (record + ffprobe h264
      1280x720); ffmpeg TX (testsrc2) -> gst RX (buffers > 100 for ~5 s).

## Half 3b — control channel v2 + CONTRACT.md v2

- [x] `control/protocol.py`: schema v2 — `hello|select|stop|status|ping`;
      `ready|status|error|pong`; `ready`/`status` carry the advertised
      `{source_id: port}` map; codes busy/unauthorized/source_unavailable/
      source_error/bad_command; strict command validation.
- [x] `control/server.py`: one exclusive controller (first authenticated
      selecter), additional connections served as **read-only viewers**
      (status/ping; select/stop answer `busy`, connection stays open);
      token auth (wrong token -> unauthorized + close); disconnect grace via
      idle timer with stale-timer guard (`_idle_stop` re-checks the
      controller slot before stopping); per-source lifecycle delegated to
      `TxRuntime` (runtime/tx_runtime.py) — engine-agnostic, both engines
      expose per-source building.
- [x] `control/client.py`: blocking connect->ready, select, status, ping,
      best-effort stop on exit; error events surface as
      `ControlRequestError` with code+message+source.
- [x] RX interactive flow in `cli/rx.py`: connect -> ready (sources + port
      map) -> numbered interactive prompt or `--source` bypass -> select ->
      media pipelines only for confirmed active sources (ports from the
      advertised map) -> stop on exit. `--list-sources` interactive now
      works (replaces the M1 stub).
- [x] TX interactive mode in `cli/tx.py`: idle + control server; static
      (`--no-control`) path unchanged; destinations still required (TX
      sends to configured destinations; RX only controls selection).
- [x] Static coexistence verified: `--no-control` + `--listen` paths keep
      using the deterministic port map (M2 tests unchanged and green).
- [x] `docs/CONTRACT.md` rewritten to **v2** (port-map formula + example,
      protocol v2 schema, viewer roles, source model, CAMSTREAM_* prefix);
      legacy v1 text preserved verbatim as an appendix.
- [x] Port-map doc-vs-code consistency test (`tests/test_contract_doc.py`).

### Verification 3b

- [x] Interactive loopback (CLI): RX connects, sees `ready` with
      `{"go2": 12350, "t1": 12351}`, selects both, both stream at ~30 fps
      (frames > 200 in ~7 s), Ctrl+C sends `stop`, TX returns to idle.
- [x] Viewer while controller active: `select` -> `busy`, connection stays
      open; `status` and `ping` work (protocol-level test at CLI fidelity).
- [x] Failure paths: wrong token -> `unauthorized` (+ close); no hello ->
      `unauthorized`; unknown source -> `source_unavailable` (connection
      survives); idle grace stops sources after the timeout; reconnect
      cancels the grace (deterministic via `controller_connected()`).
- [x] Static coexistence: `--no-control` TX + `--listen` RX with matching
      port map works without any TCP (M2 integration unchanged).

## Acceptance

- [x] 3a and 3b checklists fully green — suite total 129 passed.
- [x] `docs/CONTRACT.md` v2 merged; port-map example equals
      `contract.media_ports` (asserted by test).
- [x] NVMM path implemented; matrix cell stays "untested on Jetson";
      `resolve_encoder("auto")` picks it only when the elements exist and
      `doctor` (M4) will print the reminder.
- [x] Legacy `gstreamer/PLAN.md` unchanged except a top pointer comment to
      the new code locations (archival migration at M6).

## Findings / fixes made during M3 (carry forward)

1. **PyGObject rejects raw ints for enums** — probe masks must be
   `Gst.PadProbeType.BUFFER` and probes return `Gst.PadProbeReturn.OK`;
   `1` raises "Expected a Gst.PadProbeType" at pipeline start.
2. **Server-side read timeouts kill idle controllers** — `settimeout(0.5)`
   on the connection makes `readline()` raise every poll interval; the
   disconnect looked like a graceful controller exit and armed the idle
   timer. Client sockets are blocking; shutdown closes them explicitly to
   unblock `readline`.
3. **Idle-timer race** — a new controller's `select` can arrive before the
   old controller's FIN is processed: `cancel` may run before `arm`. Fixed
   by arming under the lock and re-checking the controller slot inside
   `_idle_stop` (stale timers no-op). Tests wait for the freed slot via
   `controller_connected()`.
4. **Interactive TX still requires destinations** (contract: TX sends to
   configured destinations; RX only controls selection) — enforced with the
   standard actionable error.
5. Cosmetic: plan headers render "(dry-run)" only during dry runs.
