# M6 — Cutover

Goal: v2 becomes *the* project: docs rewritten, legacy trees removed, folder
renamed, robot workspace repointed. Deletion is gated by a knowledge-migration
checklist — nothing leaves git history, but nothing may be lost from the
working docs either.

## Checklist

### Knowledge migration gate (verify BEFORE deleting anything)

- [ ] `docs/CONTRACT.md` v2 merged (M3) — wire truth complete.
- [ ] Pipeline descriptions (v4l2/NVMM, rtp-go2, test) live in
      `docs/gstreamer-engine.md` (write in this milestone if not yet).
- [ ] Legacy `PLAN.md` verification checklist exists as automated tests
      (M3) — list the test files here as proof.
- [ ] `docs/VDLINK.md` + datasheet intact and still referenced from the new
      README.
- [ ] Archive, don't delete: move legacy `gstreamer/PLAN.md` and the four
      `AGENTS.md` files' relevant content into `docs/history/` (git history
      also preserves them; the point is discoverable entry points).

### Docs rewrite

- [ ] Root `README.md`: new overview (purpose, roles, 4-verb quickstart,
      ladder diagram, navigation table to docs/, honest untested-cells
      table).
- [ ] `docs/cli.md`: full reference — every subcommand, flag, exit codes,
      env vars (`CAMSTREAM_*`), config precedence.
- [ ] Per-role how-tos: `docs/tx.md`, `docs/rx.md`, `docs/relay.md`
      (Purpose/Prerequisites/Steps/Verification/Troubleshooting — legacy doc
      style kept).
- [ ] `docs/config.md`: TOML schema, cameras JSON schema, `local.env` keys.
- [ ] New root `AGENTS.md` describing the v2 layout for future agent work
      (porting the still-true working rules: loopback-only testing, line
      endings per `.gitattributes`, docs-in-English, runtime outputs ignored).
- [ ] `.gitignore`/`.gitattributes` refresh for new paths (`config/local.env`,
      record/result dirs).

### Deletion

- [ ] Delete legacy trees: `ffmpeg/`, `gstreamer/`, `tools/`, `templates/`
      (their knowledge is migrated above; git history keeps everything).
- [ ] Move `scripts/` content in (setup-ip.*, firewall note) if not already;
      adjust their credential-file references from `templates/credential/`
      to `config/local.env`.

### Rename + workspace repoint

- [ ] Rename local working folder `Modules/camera-streamer` ->
      `Modules/camera-stream` (git remote unchanged — already
      `camera-stream`).
- [ ] In `UnitreeGo2/sdk_ws`: submodule already named `camera-stream`;
      update pointer to the cutover commit, run `git submodule sync`,
      commit in `sdk_ws`.
- [ ] Merge `restructure-v2` -> `main`; tag `v2.0.0-alpha.1`.

### Final verification (full ladder, honest matrix)

- [ ] Fresh `pip install -e .` from a clean venv: all subcommands import,
      `--help` green, `doctor --json` valid.
- [ ] Loopback matrix run and recorded: gst->gst, gst->ffmpeg, ffmpeg->gst,
      ffmpeg->ffmpeg (fake sources), relay forwarding, RX recording
      (ffprobe check), interactive select + viewer status + static modes.
- [ ] Update ARCHITECTURE section 15 matrix cells with dated results.
- [ ] Confirm `grep -ri vdlink src/` empty; `grep -r "import av\|import cv2"
      src/` empty.

## Acceptance

- [ ] All checklists above checked with recorded command lines.
- [ ] Clone-from-scratch test: fresh clone of the repo (as the GCS laptop
      would do) + `pip install -e .` + `camstream doctor` reaches "ready to
      stream (software path)" with zero undocumented steps.
- [ ] Robot workspace: `sdk_ws` builds with the new submodule pointer and its
      existing tests/imports unaffected (module keeps no ROS dependency).
- [ ] PLAN.md "Definition of done" items 1-6 all hold; link evidence here.
