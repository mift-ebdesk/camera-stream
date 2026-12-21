# M0 — Baseline safety

Goal: nothing can be lost when the restructure starts, and the workspace is
consistent. This milestone touches no architecture; it is pure hygiene.

## Checklist

- [ ] Review uncommitted changes and commit them:
      `gstreamer/PLAN.md` (M) and `gstreamer/rx/py/core/pipeline.py` (M) are
      currently dirty. Commit as one logical change on `main`.
- [ ] Push `main` to origin (`github.com/mift-ebdesk/camera-stream`).
- [ ] Create the working branch: `git branch restructure-v2 && git checkout
      restructure-v2`. All M1+ work happens here.
- [ ] Sync the robot workspace submodule
      (`UnitreeGo2/sdk_ws/src/camera-stream`, currently one commit behind at
      `b505b87`): pull to latest `main`, commit the pointer bump in `sdk_ws`.
- [ ] Remove stray build artifacts from disk (git-ignored anyway):
      `__pycache__/`, `*.pyc` — keep the tree visually clean.
- [ ] Record the loopback baseline of the legacy tree (this is the reference
      the new engine must match):
      - [ ] ffmpeg TX fake loopback -> RX record -> `ffprobe` reports h264 at
            profile resolution; note fps observed.
      - [ ] gstreamer TX `--fake-sources` loopback -> RX headless per legacy
            checklist; note per-source buffer rate.
      - [ ] speedtest TX/RX loopback 3 s; note throughput.
      Record commands + results in this file under "Baseline results" below.

## Acceptance

- [ ] `git status` clean on `restructure-v2`; `main` pushed.
- [ ] `sdk_ws` submodule at latest commit; its workspace builds/clones fine.
- [ ] Baseline results section below filled with real numbers.

## Baseline results

_(fill during execution: date, command, result)_

| Check | Command | Result | Date |
|---|---|---|---|
| ffmpeg loopback | | | |
| gst fake loopback | | | |
| speedtest loopback | | | |
