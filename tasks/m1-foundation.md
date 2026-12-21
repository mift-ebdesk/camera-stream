# M1 — Package foundation

Goal: the `camstream` package exists and is installable; config, contract,
spec and camera-registry modules work and are unit-tested; the CLI tree is
complete but engines are stubs — `--dry-run` everywhere is already honest.

## Checklist

### Packaging

- [ ] `pyproject.toml`: project `camstream`, `requires-python >=3.10`,
      console script `camstream = camstream.cli:main`, dependencies
      `tomli>=2.0; python_version < '3.11'`, optional extra `[ui]` ->
      `rich>=13`. No other runtime deps (P2: engines are system deps).
- [ ] `src/camstream/` layout per ARCHITECTURE section 13; `python -m
      camstream --help` works.

### Config layer (ARCHITECTURE section 9)

- [ ] `config/camstream/config.py`: built-in defaults dataclass, TOML load
      (`tomllib` on 3.11+, `tomli` fallback), `local.env` parser, merge with
      precedence CLI > env (`CAMSTREAM_*`) > file > default.
- [ ] Create committed example `config/camera-stream.toml` (role tx, thermal
      + go2 sources as comments/examples) and `config/local.env.example`.
- [ ] Unit tests: precedence matrix, malformed file errors carry actionable
      messages.

### Contract module

- [ ] `contract.py`: constants (MPEG-TS, `pkt=1316`, keyframe 1 s, GOP=fps,
      ports defaults 1234/1236), helpers: TS sync-byte check, private/loopback
      IPv4 check, total-bitrate guard vs `[link] max_mbps`.
- [ ] Unit tests for every helper.

### Spec model

- [ ] `spec.py`: `SourceSpec` (type v4l2|rtp|test + fields), `TxSpec`,
      `RxSpec` dataclasses; builder from config + CLI flags.
- [ ] Unit tests: ad-hoc syntax `v4l2:/dev/video0`, `rtp:230.1.1.1:1720`,
      `test:t1`.

### Camera registry

- [ ] `cameras/`: enumerate (Linux `v4l2-ctl --list-devices`; Windows `ffmpeg
      -list_devices -f dshow -i dummy`), capability probe, profile JSON
      generator (migrated logic from legacy `tools/camera/camera.py`).
- [ ] CLI: `camstream cameras list|probe|gen|show` wired.

### CLI skeleton

- [ ] `cli/`: full argparse tree — `tx`, `rx`, `relay`, `doctor`, `cameras`,
      `speedtest`, `udpcheck` with every flag from ARCHITECTURE section 10.
      Engines are stubs that raise "not implemented until M2/M3"; tools are
      stubs until M4.
- [ ] `--dry-run` prints: resolved config file, role, sources with resolved
      specs, **port map** (base + stable index table), destinations, engine
      choice. Must be identical in shape for tx/rx/relay.
- [ ] Port-map unit tests: stable index by sorted source id; explicit
      `--source-port ID=PORT` override.

## Acceptance

- [ ] `pip install -e .` clean on py3.10 and py3.11+; `camstream --help`
      lists all subcommands.
- [ ] `camstream tx --dry-run` with the example config prints thermal + go2
      plan and the exact port map; `camstream rx --dry-run --listen` prints
      matching ports.
- [ ] `pytest` green: config precedence, contract helpers, port map, spec
      builders, camera profile generation (with a fake probe backend).
- [ ] No `vdlink` symbols in `src/` (P6 lint check added as a test).
