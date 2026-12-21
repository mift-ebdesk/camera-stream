# M4 — Tools migration

Goal: diagnostics live as `camstream` subcommands with the layering rule
enforced, and the wire protocols of the legacy tools survive byte-for-byte so
old and new diagnostics interop during the transition.

## Checklist

### speedtest (migrate `tools/speedtest`)

- [ ] Move `core.py` / `tx.py` / `rx.py` into `camstream/tools/speedtest.py`
      (or a small package) with **no protocol change**: magic `VDLT`/`VDLP`/
      `VDLQ`/`VDLR`, little-endian header, window/cumulative loss,
      RFC3550-style jitter, ping/pong RTT.
- [ ] CLI: `camstream speedtest tx|rx|monitor` with legacy flag names
      (`--peer`, `--rate`, `--rate-mode`, `--auto-policy`, `--reverse`,
      `--port`, `--duration`, `--plain`), plus `--result-dir` /
      `CAMSTREAM_RESULT_DIR` and a minimal result writer (legacy "future
      work" finally closed).
- [ ] Interop test: new TX <-> **legacy** `tools/speedtest` RX on loopback
      (and the reverse) — proves protocol untouched.

### udpcheck (migrate `tools/udp-test`)

- [ ] `camstream/tools/udpcheck.py`: `send`/`recv` with legacy 20-byte header
      format; flags `--dest`, `--mbps`, `--seconds`, `--payload` (min 20),
      `--port`.
- [ ] Interop test against legacy `udp-test.py` both directions.

### doctor

- [ ] `cli/doctor.py` + `runtime/doctor.py`: checks — Python version, pip
      deps (`tomli` as needed, `rich` when `[ui]`), ffmpeg binary +
      version, GStreamer import + `Gst.init`, critical elements per engine
      (`x264enc`, `nvv4l2h264enc` (warn if absent: software-only),
      `tsdemux`, `udpsrc`/`udpsink`, `mp4mux`), camera access probe, config
      file sanity, port availability on loopback bind test.
- [ ] Output: green/red table + exact fix commands (`apt install
      gstreamer1.0-plugins-ugly` / `winget install Gyan.FFmpeg` / `pip
      install 'camstream[ui]'`); `--json` machine mode; exit code = number of
      failed critical checks (capped 125).
- [ ] NVMM note: on non-Jetson hosts the auto NV path check prints the
      "untested on Jetson" reminder (from M3).

### Layering enforcement

- [ ] Test `test_layering.py`: parse `camstream/tools/**` imports; fail if
      anything outside stdlib + `camstream.config` + `camstream.contract` is
      imported (ARCHITECTURE P7/D11).

### Cleanup

- [ ] `runtime/` result-dir helper shared by speedtest (and later recordings
      if needed); `.gitkeep`-style result dirs ignored by git except the
      dir itself.

## Acceptance

- [ ] `camstream speedtest tx --peer 127.0.0.1 --rate 12 --duration 3` green;
      result file written to the configured dir.
- [ ] `camstream udpcheck send --dest 127.0.0.1 --mbps 8 --seconds 3` +
      `recv` pair reports 0% loss.
- [ ] `camstream doctor --json` parses and reflects a deliberately broken
      env (e.g. hide gst via env) with correct hints.
- [ ] Legacy interop tests green both directions; layering test green.
- [ ] `pip deps` check: tools still import stdlib only (no numpy/opencv).
