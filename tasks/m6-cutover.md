# M6 — Cutover

Goal: v2 becomes *the* project: docs rewritten, legacy trees removed, folder
renamed, robot workspace repointed. Deletion is gated by a knowledge-migration
checklist — nothing leaves git history, but nothing may be lost from the
working docs either.

> Status: **DONE** (2026-12-22). `main` fast-forwarded to the cutover
> commit, tagged `v2.0.0-alpha.1` and pushed. Local working folder renamed
> to `camera-stream`; robot workspace submodule repointed. Suite: **146
> passed, 3 skipped** (legacy-interop skips by design) from a fresh clone.

## Checklist

### Knowledge migration gate (verified BEFORE deleting anything)

- [x] `docs/CONTRACT.md` v2 merged (M3).
- [x] Pipeline descriptions live in `docs/gstreamer-engine.md` (written this
      milestone) and `docs/ffmpeg-engine.md` (M2).
- [x] Legacy verification checklist exists as automated tests:
      `tests/test_gst_pipelines.py`, `tests/test_m2_loopback.py`,
      `tests/test_m3_loopback.py` (cross-engine included).
- [x] `docs/VDLINK.md` + datasheet intact and referenced from the README.
- [x] Archived: `docs/history/gstreamer-v1-plan.md` (git mv, verbatim) and
      `docs/history/agents-legacy.md` (condensed rules from the local
      `ffmpeg/AGENTS.md` + `tools/AGENTS.md`, which were untracked).

### Docs rewrite

- [x] Root `README.md`: overview, quickstart (verbs + nouns), doc map,
      honest status paragraph, layout.
- [x] `docs/cli.md`: every subcommand/flag/exit code + env vars.
- [x] `docs/tx.md`, `docs/rx.md`, `docs/relay.md` (Purpose/Prerequisites/
      Steps/Verification/Troubleshooting).
- [x] `docs/config.md`: TOML schema, cameras JSON schema, local.env keys.
- [x] Root `AGENTS.md` (local, untracked) with the v2 hard rules and the
      lint-test enforcement pointers.
- [x] `.gitignore` refreshed; `.gitattributes` unchanged (still correct).

### Deletion

- [x] Removed `ffmpeg/`, `gstreamer/`, `tools/`, `templates/` (git history
      preserves everything; knowledge gate above held).
- [x] `scripts/` now holds setup-ip.* + installer (README rewritten:
      installer superseded by `camstream doctor`); `docs/FIREWALL.md`
      relocated from `tools/firewall/`.

### Rename + workspace repoint

- [x] Local folder renamed `Modules/camera-streamer` -> `Modules/camera-stream`
      (git remote unchanged: `camera-stream`).
- [x] `sdk_ws` submodule: checkout switched to `main`, pointer updated to
      the cutover commit (`b8221f6`), committed in `sdk_ws` (`16d82c1`).
      Note: `sdk_ws` push left to the owner (it carries unrelated local WIP
      in `go2_bringup`).
- [x] `restructure-v2` fast-forward merged into `main`; tagged
      `v2.0.0-alpha.1`; both pushed.

### Final verification (full ladder, honest matrix)

- [x] Fresh clone (`/tmp/opencode/fresh-clone`) + `pip install -e '.[dev]'`:
      `pytest` -> 146 passed / 3 skipped (legacy interop skips); `camstream
      doctor` -> 11 ok / 2 warnings / 0 failed.
- [x] Loopback matrix at the cutover commit: gst->gst, gst->ffmpeg,
      ffmpeg->gst, ffmpeg->ffmpeg, relay forwarding, RX recording — all
      covered by the automated suite and green.
- [x] `grep -ri vdlink src/` -> only the git-ignored `egg-info` metadata
      (README copy); `*.py` sources clean (P6 test). `grep import av|cv2`
      -> clean (P2 test).
- [x] ARCHITECTURE section 15 matrix updated with the post-cutover cells.

## Acceptance

- [x] Clone-from-scratch test green (see above): install -> doctor ->
      "ready to stream (software path)" with zero undocumented steps.
- [x] Robot workspace: submodule at the cutover commit; module keeps no ROS
      dependency.
- [x] PLAN.md "Definition of done": items 1-4, 6 hold; item 5 (matrix)
      updated. Items explicitly deferred stay deferred: Windows real bench
      and Jetson NVMM/VDLINK hardware sessions (matrix cells marked
      untested).

## Incident recorded: credential file leak (scrubbed pre-push)

The `.gitignore` refresh in the docs commit temporarily un-ignored the
legacy `templates/credential/ips.env` (real site IPs), and `git add -A`
committed it in the first M6 commit. **The commits had not been pushed.**
Handled immediately: the credential content was recovered into the new
canonical location (`config/local.env`, git-ignored), the local history was
rewritten with a soft reset to M5 (one combined M6 commit), and verification
confirmed the blob is unreferenced (`git log --all -- templates/credential/
ips.env` is empty). Remote never received it. Lesson encoded for the future:
gitignore refreshes and `git add -A` must not land in the same commit as
path deletions; check `git status` for un-ignored secrets before committing.
