# ARCHITECTURE

Scope of this document: the design of the running system — principles,
models and structure. Operational detail lives in the linked docs:
[CONTRACT.md](CONTRACT.md) (wire format), [CLI.md](CLI.md) (commands),
[CONFIG.md](CONFIG.md) (configuration), [GUIDES.md](GUIDES.md) (recipes).

## 1. Purpose

One program that carries live camera video between a robot and a ground
station:

```text
capture -> H.264 encode -> MPEG-TS -> UDP -> (any transparent IP link)
     -> UDP -> demux -> H.264 decode -> display / record
```

Primary deployment: Jetson Orin Nano (TX) -> radio link -> GCS laptop (RX),
with an optional relay host. The link is replaceable — any transparent UDP
path works; no link or vendor is part of the code.

## 2. Design principles

| # | Principle | Consequence |
|---|---|---|
| P1 | The wire is static, the edges are dynamic | Stream format, port-map rule and control protocol are frozen in `contract.py` + `docs/CONTRACT.md`; encoder/platform choice is an edge decision (`--encoder auto`) |
| P2 | Python is the control plane only | Video frames never enter Python. GStreamer runs via PyGObject, ffmpeg via subprocess |
| P3 | One binary, three roles | `camstream tx \| rx \| relay` share one config, one contract, one control protocol |
| P4 | The contract is the single source of truth | Engines only *implement* the wire format; acceptance checks test against it |
| P5 | Config layering with fixed precedence | CLI flag > environment > config file > built-in default |
| P6 | Links and vendors are data, not code | No link-specific symbols in the core; link budget is config (`link.max_mbps`) |
| P7 | Tools are layered | `tools/` may import only `config` + `contract` |
| P8 | UX is skin | Wizard, verbs and dashboard only read/write config and render runtime state |
| P9 | Honest verification | Claims map to the engine x OS x real/fake matrix (§13) |
| P10 | The Jetson memory path is sacred | On Jetson, video stays in NVMM end-to-end (`nvv4l2h264enc`); frames are never copied into RAM |

## 3. Naming

| Thing | Name |
|---|---|
| Repository | `camera-stream` |
| Python package | `camstream` |
| Console command | `camstream` |
| Environment prefix | `CAMSTREAM_*` |

## 4. System model

| Role | Responsibility |
|---|---|
| `tx` | Enumerate sources, encode, send MPEG-TS/UDP to one or more destinations; optional control server |
| `rx` | Receive, decode, display and/or record MP4 (stream copy); interactive selection or static listen |
| `relay` | Forward MPEG-TS/UDP datagrams unchanged; engine-free socket forwarder |

```text
                +--------------------- TX ---------------------+
sources -> SourceSpec -> Engine.build_tx() -> pipeline -> udpsink
   |                                                        |
   |            (control channel TCP, JSON-lines)           |
   |                                                        v
   RX  <-- UDP MPEG-TS --  [ link: cable / radio / WiFi ]   dest(s)
   |
   +-> Engine.build_rx() -> decode -> display / record

relay: datagram forwarder between the two (no decode, no encode)
```

The relay is engine-free by design: it copies 1316-byte datagrams with
MPEG-TS validation and loop prevention. Engines therefore implement only
`build_tx` and `build_rx`.

## 5. Source model

| Type | Meaning | Instance example |
|---|---|---|
| `v4l2` | local camera capture + encode (profile from `config/cameras/*.json`) | `thermal`, `webcam0` |
| `rtp` | RTP/H.264 ingress, passthrough without decode | a robot camera multicast |
| `test` | synthetic source for hardware-free verification | `t1` |

Instances come from `[sources.*]` in the config file plus ad-hoc CLI forms
(`v4l2:/dev/video0`, `rtp:ADDR[:PORT]`, `test:t1`). Camera enumeration and
profiling live in the `cameras` module.

## 6. Port map

```text
media_port(source) = media_base + stable_index(source_id)   # sorted ids
control_port       = ports.control (default 1236)
```

Deterministic: static deployments compute the same map on both sides.
Advertised: interactive deployments receive it in the control channel's
`ready`/`status` events. Normative text: [CONTRACT.md](CONTRACT.md).

## 7. Engines

Two engines implement the same contract behind one minimal interface
(`build_tx` / `build_rx`, returning a start/stop/status Handle):

| Engine | Role | Notes |
|---|---|---|
| `gstreamer` | primary | Jetson NVMM hardware encode, RTP passthrough sources; details: [gstreamer-engine.md](ENGINES.md) |
| `ffmpeg` | fallback / baseline | subprocess argv only — no PyAV, no per-frame Python; details: [ffmpeg-engine.md](ENGINES.md) |

Shared behavior (config, credentials, control channel, relay, statistics)
lives outside engines.

## 8. Control channel

TCP, one UTF-8 JSON object per line: `hello`, `select`, `stop`, `status`,
`ping` from the RX; `ready`, `status`, `error`, `pong` from the TX. One
exclusive controller; additional connections are read-only viewers. Schema
and behaviour: [CONTRACT.md](CONTRACT.md).

## 9. Configuration

Layered config with fixed precedence: CLI flag > environment
(`CAMSTREAM_*`) > file (`config/camera-stream.toml`) > built-in defaults.
Secrets and site IPs live in `config/local.env` (git-ignored). Schema and
examples: [CONFIG.md](CONFIG.md).

## 10. CLI and UX

Noun commands are the automation surface (`tx`, `rx`, `relay`, `doctor`,
`cameras`, `speedtest`, `udpcheck` — see [CLI.md](CLI.md)); verbs are the
friendly surface (`setup`, `start`, `status`, `stop`). The dashboard is a
renderer of runtime status only; without a TTY or with `--no-ui` it degrades
to plain lines. Every failure prints one actionable hint — never a
traceback — unless `--debug`.

## 11. Tools layering

```text
     cli (tx / rx / relay)            tools (speedtest / udpcheck)
              |                              |
              +──────────────┬───────────────┘
                 config + contract      <- single source of truth
```

`camstream/tools/` imports only `config` and `contract`. That keeps a future
split into a separate distribution a small extraction instead of a refactor.

## 12. Directory structure

```text
camera-stream/
├── README.md                   # overview + quickstart
├── AGENTS.md                   # knowledge base for AI agents (local rules)
├── pyproject.toml              # package `camstream`; console script `camstream`
├── docs/                       # all documentation (see README doc map)
├── src/camstream/              # the package
│   ├── cli/                    # argparse tree + verbs
│   ├── config/                 # loader, precedence, local.env
│   ├── contract.py             # wire rules, port map, guards
│   ├── spec.py                 # TxSpec / RxSpec / SourceSpec
│   ├── cameras/                # enumeration, probe, profiles
│   ├── control/                # protocol, server, client
│   ├── engines/                # base + gstreamer + ffmpeg
│   ├── runtime/                # supervision, relay, doctor, pidstate
│   ├── ui/                     # wizard, dashboard
│   └── tools/                  # speedtest, udpcheck (layered)
├── config/                     # site config (examples committed; local.env ignored)
├── scripts/                    # install.*, setup-ip.* (device ops)
└── tests/                      # loopback suite (local environment)
```

## 13. Verification matrix

Ladder: fake sources -> loopback -> cross-engine -> real-camera bench ->
Jetson hardware (NVMM) -> radio mesh. Automated suite covers the loopback
and cross-engine cells on Linux; other cells are marked honestly:

| Path | Windows real | Linux real | Jetson real | Loopback (automated) |
|---|---|---|---|---|
| ffmpeg engine | untested | untested | untested | tested |
| gstreamer engine | untested | untested | rtp ingress probed (receive + record, ~14 fps); NVMM encode unavailable on JetPack 6.2 without DeepStream | tested |
| relay | untested | untested | untested | tested |

## 14. Design decisions

| Decision | Rationale |
|---|---|
| One repository, one binary, three roles | roles share one contract, config and protocol |
| Python = control plane; frames stay in C | latency and CPU; preserves zero-copy hardware paths |
| GStreamer primary, ffmpeg fallback | hardware encode + RTP passthrough vs universal availability |
| Generic sources `v4l2 / rtp / test` | any camera or RTP publisher is a config instance |
| Deterministic + advertised port map | static deployments need no negotiation; interactive RX never guesses |
| Relay as an engine-free forwarder | no decode anywhere; one stdlib implementation |
| Tools layered on `config + contract` | tools can be extracted later without touching the core |
| No venv in the installer; `--system-site-packages` recommended for GStreamer | system bindings (`gi`) must stay visible to the venv |
| Dashboard is a renderer; wizard writes config | UX never shapes the core |
