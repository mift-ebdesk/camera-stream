# PLAN — Restructure to camera-stream v2

Goal: rebuild the project into the architecture defined in
[ARCHITECTURE.md](ARCHITECTURE.md) — one `camstream` package, two engines,
layered config, honest testing — while **losing nothing that is proven or
known**:

- the **tested behavior** of the legacy ffmpeg engine becomes the parity
  baseline of the new ffmpeg engine (M2);
- the **knowledge** in `gstreamer/PLAN.md` (pipelines, protocol, verification
  checklist) migrates into the gstreamer engine, `docs/CONTRACT.md` v2 and
  automated tests (M3);
- the **stdlib tools** (speedtest, udp-test) migrate with their wire protocol
  intact (M4).

Strategy: **knowledge-preserving incremental rebuild**. Not a big-bang
rewrite: each milestone ends with something runnable and verifiable on
loopback; the legacy tree stays runnable until M6.

## Ground rules (apply to every milestone)

1. Test only against loopback `127.0.0.1` and fake sources. Never touch real
   IPs, firewalls, DNS or VDLINK modules. Hardware sessions are separate,
   explicit steps outside this plan.
2. Commit discipline: every task sheet item that changes code ends in a
   commit; a milestone ends in a green loopback run + tag
   (`v2-m<N>`). Work happens on branch `restructure-v2`; `main` receives
   everything at M6 cutover only.
3. Docs are English (repo convention). New code carries no `vdlink` symbols
   (ARCHITECTURE P6).
4. No new feature scope inside a milestone; new ideas go to the decision log
   discussion, not into the current task sheet.
5. Every milestone keeps `--dry-run` honest: the printed plan must match what
   a real run would do.

## Milestones

| Milestone | Theme | Gate (definition of done) | Task sheet |
|---|---|---|---|
| M0 | Baseline safety | WIP committed & pushed; workspace synced; restructure branch created; loopback baseline recorded | [tasks/m0-baseline.md](tasks/m0-baseline.md) |
| M1 | Package foundation | `pip install -e .` works; `camstream --help`; config + contract + spec + cameras modules; `camstream tx --dry-run` prints a plan derived from config | [tasks/m1-foundation.md](tasks/m1-foundation.md) |
| M2 | ffmpeg engine (behavior baseline) | static TX->RX loopback on fake + real webcam-free pipeline paths; record stream-copy; relay forward; parity flags with legacy CLI | [tasks/m2-ffmpeg-engine.md](tasks/m2-ffmpeg-engine.md) |
| M3 | gstreamer engine + control v2 | interactive select over control channel with advertised port map; fake-source loopback per legacy checklist; CONTRACT.md v2 written | [tasks/m3-gstreamer-control.md](tasks/m3-gstreamer-control.md) |
| M4 | Tools migration | `doctor`, `speedtest`, `udpcheck` as subcommands; tools-layering test green; VDLT wire protocol unchanged | [tasks/m4-tools.md](tasks/m4-tools.md) |
| M5 | UX layer | `setup` wizard writes valid config; `start/stop/status` verbs dispatch by role; error->hint discipline; `rich` dashboard with `--no-ui` fallback | [tasks/m5-ux.md](tasks/m5-ux.md) |
| M6 | Cutover | docs rewritten; legacy trees deleted; folder renamed `camera-stream`; submodule in `sdk_ws` repointed; full ladder re-run recorded | [tasks/m6-cutover.md](tasks/m6-cutover.md) |

Ordering notes:

- M1 -> M2 before M3 deliberately: the ffmpeg engine is the *tested* behavior
  baseline; getting it green first gives every later milestone a reference
  implementation to interop against.
- M3 is the largest milestone and touches the wire contract (protocol v2).
  It is split into two internally verifiable halves in its task sheet
  (engine first, control second).
- M4/M5 are independent of each other; either may follow M3.

## Out of scope (explicitly deferred)

- Real-hardware validation (Jetson NVMM, VDLINK mesh, Go2 multicast reachability) —
  separate sessions after M6; matrix cells in ARCHITECTURE section 15 stay
  marked untested until then.
- `textual` full TUI, GUI/web, RTSP/RTP/WebRTC adapters, ROS 2 integration.
- Multi-repo split of tools (D11: revisit only when a real external consumer
  exists).

## Risk register

| Risk | Mitigation |
|---|---|
| GStreamer engine regression during port | legacy `PLAN.md` verification checklist converts to automated loopback tests in M3 before any refactor; engine code ports with minimal edits first |
| Control protocol v2 breaks legacy RX interop | accepted pre-deployment; CONTRACT.md v2 written in the same milestone; legacy tree frozen and untouched until M6 |
| Python 3.10 (Jetson) lacks `tomllib` | `tomli` fallback in config loader; pinned in pyproject |
| Windows console differences (sinks, ANSI) | `rich` handles consoles; doctor detects sink availability; ffmpeg engine remains the fallback everywhere |
| UX scope creep | dashboard is renderer-only (P8); wizard writes config only; anything else needs a decision-log entry first |
| Lost knowledge during tree deletion | M6 checklist requires: CONTRACT v2 merged, pipeline descriptions in docs, verification checklist as tests, VDLINK docs intact — deletion is denied until all four hold |

## Definition of done (whole restructure)

1. `pip install -e .` on Windows, Linux and Jetson (py3.10+) yields a working
   `camstream` with all subcommands.
2. Fake-source loopback ladder green for: gst->gst, gst->ffmpeg, ffmpeg->gst,
   ffmpeg->ffmpeg, plus relay forwarding and RX recording.
3. `docs/CONTRACT.md` v2 matches implementation and port-map rule.
4. Legacy trees gone; `config/` layout live; no `vdlink` symbols in `src/`.
5. Verification matrix (ARCHITECTURE section 15) updated with honest cell
   statuses; untested cells visibly marked.
6. `sdk_ws` submodule points at the restructured tree and its loopback check
   passes.
