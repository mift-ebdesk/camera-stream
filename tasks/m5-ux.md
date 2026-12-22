# M5 — UX layer

Goal: the friendly skin from ARCHITECTURE section 11 — wizard, role verbs,
error discipline, live dashboard — built strictly as readers/writers of
config and runtime state (P8). No core changes beyond events already
exposed.

> Status: **DONE** (2026-12-22). Test suite: **149 passed**. Live acceptance
> recorded at the bottom (setup -> start -> status -> stop on loopback, and
> remote viewer status/stop against a live TX).

## Checklist

### Role verbs

- [x] `role` recognized in config (M1 schema; wizard writes it); unknown
      role at `start` -> actionable "run camstream setup" error.
- [x] `camstream start`: dispatches by role to the exact cmd_tx/cmd_rx/
      cmd_relay functions with a config-driven namespace — verbs add no
      streaming logic (P8). `--dry-run` passes through to the plan; `--yes`
      accepted everywhere.
- [x] `camstream status`: local instances via the pidfile registry
      (`config/run/<role>.json`, git-ignored, stale states auto-cleared);
      remote TX via control channel as a **read-only viewer** (status never
      claims the controller slot) printing state, configured sources and
      per-source state.
- [x] `camstream stop`: local pidfile SIGINT + wait + clear; remote
      `--tx-host` sends protocol `stop` and reports the resulting state.

### Setup wizard

- [x] `ui/wizard.py` + `cmd_setup`: role; camera enumeration pick (multi,
      tx role); destination; link budget; mode — interactive prompts, or
      zero prompts with `--yes` + flags (`--role`, `--sources`, `--dest`,
      `--max-mbps`, `--mode`, `--port`, `--control-port`).
- [x] Writes `camera-stream.toml` (hand-rendered TOML; sources tokens
      `test:t1` / `v4l2:DEV` / `rtp:ADDR[:PORT]` / camera names become
      `[sources.*]` entries) and merges `local.env`.
- [x] **local.env values never clobbered without `--force`**; existing
      config file requires `--yes`/`--force` (non-TTY refusal is an
      actionable error, tested).
- [x] Ends with a 3 s udpcheck probe to the peer and prints the daily-use
      commands (start/status/stop).
- [x] **Config-driven destinations added** (`[tx].destinations`, e.g.
      `["RX_HOST"]`): a flag-less `camstream start` now streams to the
      wizard's peer; CLI `--dest` wins per precedence. This closes a real
      design gap found by the acceptance test (interactive TX needs a
      destination even when selection comes from the control channel).

### Error discipline

- [x] `runtime/errors.py` hint mapping (M2) audited and reused by the run
      loop; all raise sites go through the standard handler — no tracebacks
      by default, `--debug` prints versions line + full traceback (tested).
- [x] `ConfigError` remains the single user-facing error vehicle; every
      raise site carries an actionable message (audited M1-M4 already).

### Dashboard

- [x] `ui/dashboard.py`: `TableDashboard` (rich Live table: source, state,
      frame, fps, kbps) with a **custom Console** so tests/streams can
      capture output; `PlainDashboard` throttled 1/s lines; rich imported
      lazily.
- [x] `--no-ui` + non-TTY detection -> plain lines with identical info;
      verified redirect-safe (no ANSI codes in captured output, tested).
- [x] TX and RX views via the shared run loop; relay view renders its own
      rows (received/forwarded/dropped_invalid/dropped_loop/bytes) from the
      forwarder status.

### Prompt polish

- [x] RX interactive selection numbered menu; `--list-sources` (M3) prints
      configured sources + ports.
- [x] Record-overwrite: existing recording paths warn (non-TTY) or confirm
      (TTY) unless `--yes` (ffmpeg itself runs with `-y` per M2).

## Acceptance

- [x] Wizard end-to-end: fresh temp dir -> `setup --yes --role tx --sources
      test:t1 --dest 127.0.0.1` -> config+local.env valid -> `start
      --dry-run` plan green -> live `start` streamed (263 frames / 8.8 s
      static tx in the manual run) -> `status` shows the instance -> `stop`
      ends cleanly and clears state.
- [x] Forced-failure hints verified (tests): missing config -> example-file
      hint; bad TOML -> error + no traceback; missing role -> setup hint.
- [x] Dashboard live during streams: rich table renders (unit-tested with a
      capturing console); `--no-ui` plain lines equivalent; no ANSI codes
      when redirected (tested).
- [x] Remote `camstream status --tx-host 127.0.0.1` works as a viewer while
      the TX runs (state + configured sources printed) and remote `stop`
      drives the TX to idle (both tested against a live gst TX).

## Findings / decisions made during M5

1. **`[tx].destinations` added to the config schema** — wizard acceptance
   exposed that a flag-less `start` had no destination source (CLI `--dest`
   was the only path). Config now carries credential-key destinations;
   precedence unchanged (CLI > env > file > default).
2. **`argparse.REMAINDER` gotcha avoided twice** — tool role flags stay in
   the tools; verbs never re-parse them.
3. **rich Live writes to its Console, not arbitrary streams** —
   `TableDashboard` accepts an optional `file` (custom Console) so tests can
   capture table output; real runs default to stdout.
4. **PlainDashboard throttling lives in render()**, so the run loop stays
   poll-driven and identical for both UI paths.
