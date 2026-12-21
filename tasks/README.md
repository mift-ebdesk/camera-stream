# tasks/ — milestone task sheets

One sheet per milestone of [PLAN.md](../PLAN.md). Sheets are working
documents: check items off as they land, commit each item separately, and do
not close a sheet until its acceptance block is fully green.

| Sheet | Milestone | Theme |
|---|---|---|
| [m0-baseline.md](m0-baseline.md) | M0 | Baseline safety: commit WIP, sync, branch, record baseline |
| [m1-foundation.md](m1-foundation.md) | M1 | Package, config, contract, spec, cameras, CLI skeleton |
| [m2-ffmpeg-engine.md](m2-ffmpeg-engine.md) | M2 | ffmpeg subprocess engine: tx / rx / relay behavior baseline |
| [m3-gstreamer-control.md](m3-gstreamer-control.md) | M3 | gstreamer engine + control protocol v2 + CONTRACT.md v2 |
| [m4-tools.md](m4-tools.md) | M4 | doctor / speedtest / udpcheck + layering rule |
| [m5-ux.md](m5-ux.md) | M5 | setup wizard, start/stop/status verbs, error hints, dashboard |
| [m6-cutover.md](m6-cutover.md) | M6 | docs rewrite, legacy deletion, folder rename, submodule repoint |

Working rules:

1. Execute sheets in order (M4/M5 may swap).
2. One checklist item = one commit on `restructure-v2`.
3. A sheet is done only when every acceptance box is checked with a dated,
   reproducible command line recorded next to it.
4. Anything learned mid-milestone that affects design goes into
   [ARCHITECTURE.md](../ARCHITECTURE.md) (decision log) in the same commit
   series, not into private notes.
