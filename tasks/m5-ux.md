# M5 — UX layer

Goal: the friendly skin from ARCHITECTURE section 11 — wizard, role verbs,
error discipline, live dashboard — built strictly as readers/writers of
config and runtime state (P8). No core changes beyond events already
exposed.

## Checklist

### Role verbs

- [ ] `role = "tx|rx|relay"` recognized in config (M1 schema already has it);
      `camstream setup` sets it.
- [ ] `camstream start`: dispatch by role -> equivalent of the role's
      subcommand with config defaults; `--yes` accepted and ignored where no
      prompt exists (consistency).
- [ ] `camstream status`: local instance state when run on the same host
      (runtime registry / pidfile in a state dir); remote TX status via
      control channel as **read-only viewer** (must not take the controller
      slot; surfaces `busy` correctly if selecting is attempted by others).
- [ ] `camstream stop`: local instance; or sends `stop` over control to a
      remote TX when `--tx-host` given.

### Setup wizard

- [ ] `ui/wizard.py` + `cli/verbs.py setup`: prompts — role; camera
      enumeration (via `cameras` module) with numbered pick (multi-select for
      TX defaults); destination IP or credential key; link budget; mode
      (interactive/static); writes `config/camera-stream.toml` +
      `config/local.env` (never overwrites existing `local.env` values
      without `--force`); ends with a 3 s `udpcheck` link probe and prints
      the resulting "daily use" commands.
- [ ] Non-interactive parity: every prompt has a flag (`--role`, `--sources`,
      `--dest`, `--max-mbps`, `--mode`); `--yes` uses flags/defaults with zero
      prompts (CI-able).

### Error discipline

- [ ] `runtime/errors.py`: mapping exception classes/exit paths -> short
      message + one hint (plugin install commands, `--engine ffmpeg`
      fallback, config pointer, doctor suggestion).
- [ ] Top-level handler: no tracebacks by default; `--debug` prints full
      traceback + env summary for bug reports.
- [ ] Audit every existing raise site: message must be actionable or mapped.

### Dashboard

- [ ] `ui/dashboard.py`: `rich.live` table per source — id, state, fps,
      bitrate, loss, port, record path; subscribes to runtime stats events
      only (renderer, no logic).
- [ ] Fallbacks: `--no-ui` and non-TTY detection -> plain lines (1/s) with
      identical information; redirect-to-file safe.
- [ ] TX, RX and relay views (relay shows forward rate + drop count).

### Prompt polish

- [ ] RX interactive selection numbered menu with source metadata from
      `ready` (type, resolution, ports); `--list-sources` prints the same
      table and exits.
- [ ] All destructive/ambiguous prompts (overwrite config, record path
      exists) confirm unless `--yes`.

## Acceptance

- [ ] Wizard end-to-end on loopback: fresh temp config dir -> `camstream
      setup --yes --role tx --sources test:t1 --dest 127.0.0.1` -> `camstream
      start --dry-run` plan valid -> real `start` streams; `status` shows the
      source; `stop` ends cleanly.
- [ ] Forced-failure hints verified: engine gst missing plugin (env-simulated),
      port occupied, bad config key — each prints a hint, none prints a
      traceback (without `--debug`).
- [ ] Dashboard live-updates during a fake-source loopback stream; `--no-ui`
      logs equivalent info; output redirect contains no ANSI codes.
- [ ] Remote `camstream status --tx-host 127.0.0.1` works while an RX holds
      the controller (viewer path), and reports `busy` reason if asked to
      select.
