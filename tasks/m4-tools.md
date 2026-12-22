# M4 — Tools migration

Goal: diagnostics live as `camstream` subcommands with the layering rule
enforced, and the wire protocols of the legacy tools survive byte-for-byte so
old and new diagnostics interop during the transition.

> Status: **DONE** (2026-12-22). Test suite: **138 passed** including
> legacy-interop both directions (speedtest and udpcheck), layering
> enforcement, doctor unit checks with injected failures, and P6 lint.

## Checklist

### speedtest (migrated `tools/speedtest`)

- [x] `camstream/tools/speedtest/{core,tx,rx}.py` — migrated with **no
      protocol change**: `VDLT`/`VDLP`/`VDLQ`/`VDLR` magics,
      `struct.Struct("<4sIQI")` little-endian header, window/cumulative
      loss, RFC3550-style jitter, ping/pong RTT. Only the plumbing changed:
      the legacy `sys.path`/`importlib` loader replaced by relative imports,
      and credential resolution through `CamStreamEnv` (same key semantics:
      `--peer RX_HOST`, `--dest RX_HOST`, `BROADCAST_ADDRESS`).
- [x] CLI: `camstream speedtest tx|rx` with legacy flag names (`--peer`,
      `--rate`, `--mode speedtest|monitor`, `--rate-mode`, `--auto-policy`,
      `--reverse/--no-reverse`, `--port`, `--duration`, `--plain`,
      `--no-color`) plus `--result-dir` / `CAMSTREAM_RESULT_DIR`.
- [x] Result writer (legacy "future work" closed): TX writes
      `results/speedtest-<stamp>.json` with mode, peers, duration, packets,
      bytes, average/peak Mbps, verdict; failures are non-fatal notes.
      `config.result_dir()` helper (P7-allowed: lives in the config layer).
- [x] Interop tests: **new TX <-> legacy rx** (telemetry back, loss 0.00,
      result file) and **legacy tx <-> new rx** (cumulative loss 0.00) —
      both green, protocol untouched.

### udpcheck (migrated `tools/udp-test`)

- [x] `camstream/tools/udpcheck.py`: `send`/`recv` with the legacy 20-byte
      header byte-exact; flags per sheet (`--dest`, `--port`, `--mbps`,
      `--seconds`, `--payload` min 20, `--bind`); `--dest IP[:PORT]` splits
      port override; credential key resolution.
- [x] Interop tests both directions: new send -> legacy recv and legacy
      send -> new recv, both loss 0.00%.
      (Test-ordering note: the connected-UDP legacy sender must start after
      the receiver binds, or ICMP-refused kills it — encoded in the test.)

### doctor

- [x] `runtime/doctor.py` + `cli/doctor.py`: checks — Python >= 3.10;
      config file load; engine resolution (auto/gst/ffmpeg); ffmpeg binary
      + version; GStreamer binding; critical elements per engine (`x264enc`,
      `tsdemux`, `udpsrc`, `udpsink`, `mp4mux`); `nvv4l2h264enc` (absent ->
      warn with the "NVMM path untested on real Jetson" reminder, present ->
      info with the same reminder); camera enumeration; config port bind
      probe on loopback.
- [x] Output: `[ ok ]/[warn]/[FAIL]` lines (Windows-console-safe marks) +
      exact fix commands as hints; `--json` machine mode with
      checks+summary; exit code = failed critical count capped at 125.
- [x] NVMM reminder wired (M3 hand-off) — verified present on this
      non-Jetson host.

### Layering enforcement

- [x] `tests/test_layering.py`: AST-based import scan over
      `camstream/tools/**` — only stdlib + `camstream.config` +
      `camstream.contract` (+ intra-tools relative imports) allowed;
      belt-and-braces banned-import test (numpy/cv2/av/rich/gst).

### Cleanup

- [x] `config.result_dir()` shared helper (CAMSTREAM_RESULT_DIR, site-local
      `results/` default); `results/` git-ignored; `cli/stubs.py` deleted —
      all three stub commands are now real implementations.

## Acceptance

- [x] `camstream speedtest tx --peer 127.0.0.1 --mode monitor --rate 12
      --duration 3` green: 12.00 Mbps, loss 0.00 %, jitter 0.2 ms; result
      file written to the configured dir and JSON-valid.
- [x] `camstream udpcheck send --dest 127.0.0.1:... --mbps 4 --seconds 2` +
      `recv` pairs report loss 0.00% in both interop directions.
- [x] `camstream doctor` live: 12 ok / 1 warning (NV absent, expected on
      non-Jetson) / 0 failed, exit 0; `--json` shape asserted by test and
      broken-env simulation via monkeypatched probes (missing ffmpeg ->
      FAIL + exact apt/winget hint, exit code reflects it).
- [x] Legacy interop tests green both directions (speedtest, udpcheck);
      layering test green; tools import stdlib only.
- [x] P6 lint still green (legacy "VDLINK" UI banners renamed to
      "camera-stream Speedtest" in the migrated copies — output text only,
      wire protocol untouched).

## Findings / decisions made during M4

1. **Role flags live in the tools, not the CLI tree** — `speedtest_args` /
   `udpcheck_args` use `argparse.REMAINDER` so each tool owns its legacy
   flag definitions (no duplicated truth; `camstream speedtest tx --help`
   prints the tool's own help).
2. Legacy `resolve_endpoint`/`resolve_credential` semantics preserved via
   `CamStreamEnv.resolve` + a small key-or-literal lookup; the legacy
   `CredentialError` paths became simple empty-value checks.
3. The connected-UDP legacy sender crashes (unhandled
   `ConnectionRefusedError`) if started before the receiver binds — encoded
   in the interop test ordering; noted as legacy behavior, not fixed there
   (legacy tree is frozen until M6).
