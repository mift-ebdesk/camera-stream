# M1 — Package foundation

Goal: the `camstream` package exists and is installable; config, contract,
spec and camera-registry modules work and are unit-tested; the CLI tree is
complete but engines are stubs — `--dry-run` everywhere is already honest.

> Status: **DONE** (2026-12-21, commit series on `restructure-v2`).
> Test suite: **74 passed** (`python -m pytest`). Acceptance commands and
> outputs recorded below.

## Checklist

### Packaging

- [x] `pyproject.toml`: project `camstream`, `requires-python >=3.10`,
      console script `camstream = camstream.cli:main`, dependencies
      `tomli>=2.0; python_version < '3.11'`, optional extras `[ui]` -> rich
      (planned M5) and `[dev]` -> pytest. No other runtime deps (P2).
- [x] `src/camstream/` layout per ARCHITECTURE section 13; `python -m
      camstream --help` works; `camstream --version` reports
      `0.1.0.dev0`.

### Config layer (ARCHITECTURE section 9)

- [x] `config/` package (`src/camstream/config/loader.py`): built-in
      defaults (`DEFAULTS` dict — deviation note 1), TOML load
      (`tomllib` on 3.11+, `tomli` fallback), `local.env` parser
      (utf-8-sig, quotes, comments), deep merge with precedence
      CLI > env (`CAMSTREAM_*`) > file > default.
- [x] Committed examples: `config/camera-stream.toml.example` and
      `config/local.env.example` (deviation note 2); `config/local.env`
      git-ignored (`.gitignore` updated).
- [x] Unit tests: precedence matrix, malformed TOML, unknown role/type,
      rtp source requirements, tx.sources dangling references, env int
      coercion, credential resolution (literal/key/default-key).

### Contract module

- [x] `contract.py`: TS constants (188/7/1316, sync byte), codec rules,
      default ports 1234/1236, `media_ports()` deterministic rule + collision
      detection, `is_mpegts_payload()`, `is_private_ipv4()` (IPv4-only per
      contract), `check_total_bitrate()` guard with unknown-bitrate
      reporting.
- [x] Unit tests for every helper (`tests/test_contract.py`).

### Spec model

- [x] `spec.py`: `SourceSpec` / `TxSpec` / `RxSpec` / `RelaySpec` +
      `ResolvedDest`; builders from (args, config, local.env) with
      validation; `format_tx_plan` / `format_rx_plan` / `format_relay_plan`
      renderers (same shape across roles).
- [x] Unit tests: ad-hoc syntax `v4l2:/dev/video0`, `rtp:ADDR[:PORT]`,
      `test:NAME` (+ errors), selection priority (`--source` > `--camera` >
      `--all` > config default), fake-source marking, port overrides and
      collisions, destination credential resolution, listen/interactive RX.

### Camera registry

- [x] `cameras/`: enumerate (Linux `v4l2-ctl --list-devices` parse, first
      /dev node per camera; `/dev/video*` fallback; Windows dshow via
      ffmpeg), capability probe (`--list-formats-ext` parser, max-fps per
      size), profile generator (schema v1, `max` from probe with 0.1 bpp
      estimate), built-ins `lr`/`hd` per contract.
- [x] CLI: `camstream cameras list|probe|gen|show` wired; runner injectable
      for hardware-free tests; verified against the legacy
      `JETSON-THERMAL-0.json` profile file (schema-compatible, loads and
      resolves: hd 720x480@25, 3000 kbps).

### CLI skeleton

- [x] Full argparse tree — `tx`, `rx`, `relay`, `doctor`, `cameras`,
      `speedtest`, `udpcheck` with the ARCHITECTURE section 10 flag set;
      `doctor`/`speedtest`/`udpcheck` raise `StubCommand` pointing at M4.
- [x] `--dry-run` prints resolved config path, engine resolution, sources
      with resolved profiles, **port map**, destinations (with credential
      notes), and the bitrate guard — identical shape for tx/rx/relay.
- [x] Port-map unit tests: stable index by sorted id, overrides, collision
      error.

## Acceptance

- [x] `pip install -e .` in a py3.10 venv (`/tmp/opencode/venv`,
      `--system-site-packages`); note: venv's bundled pip was too old for
      PEP 660 — upgraded to pip 26.3 first. py3.11+ path (tomllib) guarded
      but not exercised on this host (no 3.11 available).
- [x] `camstream --help` lists all subcommands; `python -m camstream` works.
- [x] `camstream tx --dry-run` on a site config prints the thermal+go2 plan
      with the exact port map; `camstream rx --dry-run --listen` prints the
      matching map (`t1=1234 thermal=1235`).
- [x] `pytest` green: 74 tests (config precedence, contract helpers, port
      map, spec builders, camera parse/generate/resolve, P6 no-vdlink lint).
- [x] No `vdlink` symbols in `src/` (enforced by `tests/test_no_vdlink.py`).

## Deviations / decisions made during execution

1. Sheet said `config/camstream/config.py` dataclass defaults → implemented
   as package `src/camstream/config/loader.py` with a `DEFAULTS` dict (deep
   merge semantics fit TOML better than dataclasses; behavior identical).
2. Example config committed as `config/camera-stream.toml.example` (not the
   live `camera-stream.toml`) to mirror the legacy `ips.example.env`
   convention — a fresh clone gets examples, not a site config that shadows
   real use.
3. `--debug` flag (full traceback) added already in M1 instead of M5 — cheap
   and needed while developing milestone code.
4. Legacy fix recorded en route: `tests` revealed `cameras list` parse must
   keep only the first `/dev/video*` node per camera (second node is
   metadata-only).

## Acceptance evidence (abridged)

```text
$ camstream tx --dry-run --engine ffmpeg --source thermal --dest 127.0.0.1 --no-control
camera-stream plan (dry-run)
  command:      tx
  engine:       ffmpeg
  mode:         static (no control channel)
  sources:      1
    thermal      v4l2  camera=thermal hd 720x480@25 3000 kbps
  port map:     thermal=1234
  destinations: 1
    127.0.0.1:1234
  bitrate:      known total 3.0 Mbps of 24 Mbps budget

$ camstream rx --dry-run --listen --source t1,thermal --engine ffmpeg
  ...
  port map:     t1=1234 thermal=1235

$ camstream tx --dry-run --source t1 --no-control --dest RX_HOST:9999   # with local.env
  destinations: 1
    192.168.1.50:9999 [from RX_HOST]

$ camstream speedtest tx --peer 127.0.0.1
camstream: error: speedtest lands in M4 — see tasks/m4-tools.md
```
