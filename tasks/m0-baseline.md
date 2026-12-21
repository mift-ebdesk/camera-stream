# M0 — Baseline safety

Goal: nothing can be lost when the restructure starts, and the workspace is
consistent. This milestone touches no architecture; it is pure hygiene.

> Execution note (2026-12-21): the repo's active development branch is
> `development` (3 commits ahead of `main`; `main` has no unique commits).
> M0 therefore committed on `development`, created `restructure-v2` from it,
> and left `main` untouched — `main` receives everything at M6 cutover,
> exactly as PLAN.md intends.

## Checklist

- [x] Review uncommitted changes and commit them — done: `849f62e`
      "gstreamer rx: fix udpsrc caps to video/mpegts and record loopback
      verification" (caps fix + its documentation, one logical change on
      `development`).
- [x] Push the development branch to origin — done: `7f53cf8..849f62e
      development -> development`.
- [x] Create the working branch — done: `restructure-v2` cut from
      `development`; planning docs committed as `e36e0af` (first restructure
      commit) and pushed with `-u`.
- [x] Sync the robot workspace submodule — done:
      `UnitreeGo2/sdk_ws/src/camera-stream` pulled `b505b87` -> `849f62e`;
      pointer bump committed in `sdk_ws` as `e81aa4f`. User's local
      modification `src/go2_bringup/launch/go2_remote.launch.py` left
      untouched.
- [x] Remove stray build artifacts: all `__pycache__/` and `*.pyc` deleted.
- [x] Record the loopback baseline of the legacy tree — results below.

## Acceptance

- [x] `git status` clean on `restructure-v2`; development branch pushed.
- [x] `sdk_ws` submodule at latest commit; pointer committed.
- [x] Baseline results section below filled with real numbers.

## Baseline results

Environment: Python 3.10.12, ffmpeg 4.4.2, GStreamer 1.20.3 + PyGObject,
PyAV 12.3.0 (note: below the legacy `requirements.txt` pin `av>=19` — this
matters, see finding F1). No camera hardware; loopback only. Date: 2026-12-21.

| Check | Command (abridged) | Result | Date |
|---|---|---|---|
| ffmpeg loopback | TX: `ffmpeg -re -f lavfi -i testsrc2=1280x720:30 -c:v libx264 -preset veryfast -tune zerolatency -bf 0 -sc_threshold 0 -pix_fmt yuv420p -g 30 -f mpegts udp://127.0.0.1:1234?pkt_size=1316` (8 s); RX: `ffmpeg -i udp://...?timeout=2000000 -c copy -f mp4` | ffprobe: `h264, 1280x720, 30/1, nb_frames=237, duration=7.9` -> **30.0 fps**; record is stream-copy | 2026-12-21 |
| gst fake loopback | TX: `gstreamer/tx/py/tx.py --dest 127.0.0.1 --fake-sources go2`; RX: `gstreamer/rx/py/rx.py --tx-host 127.0.0.1 --source go2 --headless` | IDLE -> `select go2` -> streaming; RX steady **28.5 buffers/s**; clean `stop` on RX exit; TX returned to IDLE | 2026-12-21 |
| speedtest loopback | TX: `tools/speedtest/tx.py --peer 127.0.0.1 --mode monitor --rate 12 --duration 5`; RX on :1234 | **12.00 Mbps sustained, 0.00 % loss, jitter 0.3 ms**, RTT ~3.6-5.4 ms (ramp mode) | 2026-12-21 |

### Findings (carry into M1/M2 design)

- **F1 — legacy PyAV RX record path is broken on this environment.**
  `ffmpeg/rx/py/rx.py --record` crashes: `OutputContainer has no attribute
  'add_stream_from_template'` with installed PyAV 12.3.0 (pin says `av>=19`).
  Baseline recording was taken with the ffmpeg CLI itself (which is exactly
  the v2 design: subprocess-only). Reinforces ARCHITECTURE P2/D5; no fix will
  be invested in the legacy path.
- **F2 — ffmpeg UDP RX must set a socket read timeout.** With TX stopped, a
  receiver blocked in `recvfrom` never consults the interrupt callback:
  SIGINT graceful shutdown hung indefinitely. Fix used:
  `udp://...?timeout=2000000` plus `timeout -k` fallback. v2 ffmpeg RX argv
  builders must always set the udp `timeout` parameter. (Also: never `pkill
  -f` with a pattern contained in the invoking shell's own command line.)

### Reference numbers for v2 acceptance

- Loopback fps target confirmed achievable: 30.0 fps at 720p `hd` profile.
- gst headless steady-state: ~28-29 buffers/s (matches legacy PLAN.md notes).
- Loopback speedtest reference: 12 Mbps sustained, 0 % loss, jitter < 0.5 ms.
