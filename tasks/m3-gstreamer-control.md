# M3 — gstreamer engine + control protocol v2

Goal: the Jetson-path engine plus the interactive control channel, including
the one wire-contract revision (v2). This is the largest milestone; execute
its two halves strictly in order.

## Half 3a — gstreamer engine

### Builders

- [ ] `engines/gstreamer/gstcommon.py`: contract tail in ONE helper —
      `mpegtsmux alignment=7` -> `udpsink sync=false host=.. port=..` (+ `tee
      queue udpsink` per extra unicast dest; broadcast = udpsink to broadcast
      address).
- [ ] TX sources, porting pipeline descriptions verbatim from legacy
      `gstreamer/PLAN.md`:
      - `v4l2`: caps per camera profile -> `videoconvert ! videoscale` ->
        encoder `auto` (x264enc default; `nvvidconv` + NVMM +
        `nvv4l2h264enc` when `--encoder nvv4l2h264enc|auto` and elements
        exist) -> `h264parse config-interval=1`.
      - `rtp` (go2 instance): `udpsrc address=MCAST port=1720
        multicast-iface=.. buffer-size=524288` -> caps -> `rtpjitterbuffer
        latency=10 drop-on-latency=true` -> `rtph264depay` -> `h264parse
        config-interval=1` (passthrough, no decode).
      - `test`: `videotestsrc is-live=true`.
- [ ] `engines/gstreamer/rx.py`: per-source pipeline `udpsrc` (caps
      `video/mpegts,systemstream=true`, buffer-size) -> `tsdemux` -> `h264parse`
      -> display (`autovideosink`, one titled window per source) |
      headless (`fakesink` + pad probes for stats) | record (`h264parse` ->
      `mp4mux` -> filesink, stream copy).
- [ ] Encoder detection via `Gst.ElementFactory.make` probe (auto rule),
      element-missing errors mapped to install hints.
- [ ] Bus error/EOS -> source state `error` + status event (wire exists only
      after 3b; log-only until then).

### Verification 3a (before touching control)

- [ ] Convert legacy `PLAN.md` "Verification performed" checklist into pytest
      loopback integration tests: fake go2 -> 1316-byte TS datagrams on the
      expected port; `select`-less static TX; fake thermal encode path;
      RX headless per source; recording via gst path probed with ffprobe.
- [ ] Cross-engine: gst TX (test source) -> ffmpeg-engine RX; ffmpeg TX
      (testsrc2) -> gst RX. Both green.

## Half 3b — control channel v2 + CONTRACT.md v2

- [ ] `control/protocol.py`: schema v2 — commands `hello|select|stop|status|
      ping`, events `ready|status|error|pong`; `ready`/`status` carry
      `{source_id: media_port}` map; codes: `busy`(controller taken),
      `unauthorized`, `source_unavailable`, `source_error`, `bad_command`.
- [ ] `control/server.py` (TX side): one exclusive controller (`select`
      rights), additional connections served as **read-only viewers**
      (status/ping only) — replaces v1 busy-and-close (D-log section 8 of
      ARCHITECTURE); token auth; `--idle-timeout` grace to IDLE.
- [ ] `control/client.py` (RX side): connect -> `ready` -> interactive
      numbered prompt or `--source` bypass -> `select` -> await
      status/errors -> per-source media pipelines start only on confirmed
      active sources; `stop` on clean exit.
- [ ] TX `select` semantics: start newly requested, controlled-NULL stop the
      rest, partial failure reports per-source errors while others continue.
- [ ] Static modes unaffected: `--no-control` TX and `--listen` RX bypass the
      channel entirely and rely on the deterministic port map.
- [ ] Update `docs/CONTRACT.md` to **v2**: port-map rule (formula + stable
      index definition), protocol v2 schema, read-only viewers, source model
      (`v4l2|rtp|test` + go2-as-config note), acceptance matrix refresh.
      Legacy v1 sections preserved as an appendix for reference.

### Verification 3b

- [ ] Interactive loopback: TX fake sources; RX connects, sees `ready` with
      port map, selects `both`, both sources stream, per-source fps > 20;
      `q`/Ctrl+C sends `stop`, TX returns to IDLE.
- [ ] Second connection while controller active: can run `status` (viewer),
      cannot `select` (`busy` code) — connection stays open.
- [ ] Failure paths: wrong token -> `unauthorized`; unknown source ->
      `source_unavailable`; bus-error injection -> `source_error` + others
      continue; disconnect -> 5 s grace -> IDLE; re-connect cancels grace.
- [ ] Static coexistence: `--no-control` TX + `--listen` RX with matching
      port map works without any TCP.

## Acceptance

- [ ] 3a and 3b checklists fully green with commands recorded here.
- [ ] `docs/CONTRACT.md` v2 merged; port map formula identical to
      implementation (a test reads both: doc snippet vs `contract.py`).
- [ ] NVMM path implemented but its matrix cell remains "untested on Jetson";
      `doctor` prints that warning when it auto-selects NV elements.
- [ ] Legacy `gstreamer/PLAN.md` unchanged (archival migration happens in
      M6); a pointer comment at its top notes where knowledge now lives.
