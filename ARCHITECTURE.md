# ARCHITECTURE — camera-stream v2

Status: approved design (discussion, December 2026). Implementation is tracked in
[PLAN.md](PLAN.md) and [tasks/](tasks/README.md). Nothing in this document is
implemented yet; the current tree is the legacy v1 layout and stays runnable
until the cutover milestone (M6).

Boundary of this document: it defines the **code architecture**. The **wire
format** remains defined by [docs/CONTRACT.md](docs/CONTRACT.md); that document
is revised to protocol v2 during milestone M3, not by this file.

## 1. Purpose

One program that carries live camera video between a robot and a ground
station:

```text
capture -> H.264 encode -> MPEG-TS -> UDP -> (any transparent IP link)
     -> UDP -> demux -> H.264 decode -> display / record
```

Primary deployment: Jetson Orin Nano (TX) -> VDLINK COFDM link -> GCS laptop
(RX), with an optional relay host. The link is replaceable: VDLINK is one
instance of "a transparent UDP path", never part of the code.

## 2. Design principles

| # | Principle | Consequence |
|---|---|---|
| P1 | The wire is static, the edges are dynamic | Stream format, port-map rule and control protocol are frozen in `contract.py` + `docs/CONTRACT.md`; encoder/platform choice is an edge decision (`--encoder auto`) |
| P2 | Python is the control plane only | Video frames never enter Python. GStreamer runs via PyGObject, ffmpeg via subprocess. No PyAV, no per-frame Python loops, no `cv2` in stream paths |
| P3 | One binary, three roles | `camstream tx | rx | relay` subcommands share one config, one contract, one control protocol |
| P4 | Contract is the single source of truth | Engines only *implement* the contract; acceptance tests check against it, not against engine quirks |
| P5 | Config layering with fixed precedence | CLI flag > environment > config file > built-in default. A bare `camstream tx` must work once config exists |
| P6 | VDLINK is data, not code | No `vdlink` symbols in the core. It appears only as doc content, config values (`max_mbps = 24`) and examples |
| P7 | Tools are layered | `tools/` may import only `config` + `contract`. Never engines, specs, cameras, runtime |
| P8 | UX is skin | Wizard, verbs (`start/stop/status`), dashboard only read/write config and query runtime state. UX never shapes the core |
| P9 | Honest testing | Claims of "tested" map to an explicit engine x OS x real/fake matrix (section 15). Untested cells stay marked untested |
| P10 | Jetson memory path is sacred | On Jetson, video stays in NVMM end-to-end (`nvv4l2h264enc`). Pulling frames into RAM (the legacy PyAV path) is prohibited in v2 |

## 3. Naming

| Thing | Name |
|---|---|
| GitHub repo | `camera-stream` (already the remote name) |
| Local working folder | `camera-stream` (rename of current `camera-streamer` happens in M6) |
| Python package | `camstream` |
| Console command | `camstream` |
| Environment prefix | `CAMSTREAM_*` (replaces legacy `CAMERA_STREAMER_*`) |

## 4. System model

### 4.1 Roles

| Role | Responsibility | Notes |
|---|---|---|
| `tx` | Enumerate sources, encode, send MPEG-TS/UDP to one or more destinations | Optional TCP control server; optional local preview |
| `rx` | Receive MPEG-TS/UDP, decode, display and/or record MP4 (stream copy) | Interactive selection via control channel, or static `--listen` |
| `relay` | Forward MPEG-TS/UDP datagrams unchanged; optional local preview | **Engine-free by design** (section 4.3) |

### 4.2 Data flow

```text
                +--------------------- TX ---------------------+
sources -> SourceSpec -> Engine.build_tx() -> pipeline -> udpsink
   |                                                        |
   |            (control channel TCP, JSON-lines)           |
   |                                                        v
   RX  <-- UDP MPEG-TS --  [ link: cable / VDLINK / WiFi ]  dest(s)
   |
   +-> Engine.build_rx() -> decode -> display / record

relay: socket forwarder between the two (no decode, no encode)
```

### 4.3 Relay is engine-free

Relay never decodes or encodes; it copies 1316-byte datagrams. It is
implemented once as a socket forwarder in `runtime/relay.py` with the legacy
guarantees: MPEG-TS validation (TS sync byte check), loop prevention,
destinations restricted to private/loopback IPv4. At the contract maximum
(24 Mbps) this is ~2.3k datagrams/s of small socket writes — acceptable for a
control-plane process. Engines therefore only implement `build_tx` and
`build_rx`. If a future link budget ever outgrows the Python forwarder, an
engine-provided passthrough pipeline becomes an alternative implementation
behind the same CLI; that is a deliberate "later" decision.

## 5. Source model

Sources are generic and instance-based. No robot or device name is hard-coded
in the core.

| Type | Meaning | Instance examples |
|---|---|---|
| `v4l2` | Local camera capture + encode (profile from `config/cameras/*.json`) | `thermal`, `webcam0` |
| `rtp` | RTP/H.264 ingress, passthrough (no decode/re-encode), repackaged to MPEG-TS | `go2` (Unitree multicast `230.1.1.1:1720`) |
| `test` | `videotestsrc` / `testsrc` for hardware-free verification | `t1` |

- Instance registry: `[sources.*]` in `config/camera-stream.toml` plus
  `config/cameras/*.json` for v4l2 profiles.
- Ad-hoc CLI syntax for one-off sources: `--source v4l2:/dev/video0`,
  `--source rtp:230.1.1.1:1720`, `--source test:t1`.
- The legacy hard-coded pair (`go2`, `thermal`) becomes two config instances:
  `go2` is an `rtp` source, `thermal` is a `v4l2` source with a camera profile.
- `cameras` module (enumeration, capability probe, profile generation) backs
  the registry; probe logic is migrated from legacy `tools/camera`.

## 6. Port map

Legacy hard-coding (`go2=1234`, `thermal=1235`) is replaced by a
**deterministic, advertised port map**:

```text
media_port(source) = --port BASE + stable_index(source_id)   # stable = sorted source ids
control_port       = --control-port (default 1236)
```

- Deterministic: static (no-control) deployments can compute the map on both
  sides without negotiation.
- Advertised: `ready` and `status` control events carry
  `{source_id: media_port}` so interactive RX never guesses.
- The exact rule belongs to `docs/CONTRACT.md` v2 (updated in M3), not to code
  folklore.

## 7. Engines

Two engines implement the same contract; engine selection is `--engine
auto|gst|ffmpeg` (auto = gst when its import and plugins are present, else
ffmpeg).

### 7.1 Interface

```python
class Engine(Protocol):
    def build_tx(self, spec: TxSpec) -> Handle: ...   # start/stop/status per source
    def build_rx(self, spec: RxSpec) -> Handle: ...
```

`Handle` exposes start/stop/status and bus/process events; supervision,
statistics and logging live in `runtime/`, not in engines.

### 7.2 GStreamer engine (primary; Jetson path)

- Built via PyGObject; one `Gst.Pipeline` per active source; contract tail
  (`mpegtsmux alignment=7`, `udpsink sync=false`, `tee` for multi-unicast)
  applied in exactly one builder helper.
- Pipeline descriptions carry over from legacy `gstreamer/PLAN.md`:
  - `v4l2` source: capture -> convert/scale -> `x264enc tune=zerolatency
    bframes=0` or NVMM path (`nvvidconv` + `nvv4l2h264enc`) selected by
    `--encoder auto`.
  - `rtp` source: `udpsrc` (multicast) -> jitterbuffer -> `rtph264depay` ->
    `h264parse` -> mux (passthrough, no decode).
  - `test` source: `videotestsrc`.
- NVMM path ships marked **untested on real Jetson** until a matrix cell says
  otherwise.

### 7.3 ffmpeg engine (fallback; Windows-tested behavior baseline)

- Pure subprocess: argv builders + process supervision. No PyAV, no frame
  loops anywhere.
- Behavior parity target: legacy tested CLI semantics (`--camera`, `--profile
  lr|hd|max`, `--dest`, `--bitrate`, `--gop`, `--record` MP4 stream-copy,
  `--broadcast`).

### 7.4 What engines do NOT do

No config parsing, no credential resolution, no control protocol, no relay,
no statistics — all shared modules. This is what keeps the engine directories
small and the contract enforceable in one place.

## 8. Control protocol v2 (summary)

TCP, one UTF-8 JSON object per line. Full schema lives in
`docs/CONTRACT.md` v2 (M3); architectural facts only here.

- Commands: `hello` (token), `select {sources}`, `stop`, `status`, `ping`.
- Events: `ready` (configured sources + **port map**), `status` (per-source
  state: `idle|starting|streaming|error`), `error`, `pong`.
- One exclusive **controller** may `select`; additional connections are
  accepted as **read-only viewers** (`status`/`ping` only). This replaces the
  v1 hard `busy`-and-close so `camstream status` from a second terminal does
  not fight the active RX. (v1 closed extra connections with `busy`.)
- Control loss: TX keeps streams for `--idle-timeout` seconds (default 5),
  then stops to `IDLE`.

## 9. Configuration

Files (all under `config/`):

| File | Committed | Content |
|---|---|---|
| `camera-stream.toml` | yes | role, link budget, ports, mode, sources, relay/rx/tx options |
| `cameras/*.json` | yes | per-camera profiles (`lr`, `hd`, `max`, `custom`), generated by `camstream cameras gen` |
| `local.env` | **no** (git-ignored) | secrets and site IPs: `TX_HOST`, `RX_HOST`, `BROADCAST_ADDRESS`, `MASK`, `CAMSTREAM_TOKEN` |

Precedence: CLI flag > environment > config file > built-in default.
Python 3.10 (Jetson Ubuntu 22.04) has no `tomllib`; the loader uses `tomli`
with a fallback to `tomllib` on 3.11+.

Sketch:

```toml
role = "tx"                 # tx | rx | relay — enables the setup/start/stop/status verbs

[link]
max_mbps = 24               # budget guard; VDLINK value is an example, not a code symbol

[ports]
media_base = 1234
control = 1236

[tx]
mode = "interactive"        # interactive | static
sources = ["thermal", "go2"]

[sources.thermal]
type = "v4l2"
camera = "thermal"          # -> config/cameras/thermal.json

[sources.go2]
type = "rtp"
address = "230.1.1.1"
port = 1720
iface = "enP8p1s0"
latency_ms = 10

[rx]
record_dir = "record"

[relay]
destinations = []           # filled per site or via CLI
```

## 10. CLI surface

Global flags (all subcommands): `--config PATH`, `--engine auto|gst|ffmpeg`,
`--dry-run` (mandatory support everywhere), `-v/--log-level`, `--version`.

### 10.1 Role subcommands

**`camstream tx`**

| Group | Options |
|---|---|
| Sources | `--source ID[,ID]` (config ids or ad-hoc `type:arg`), `--all`, `--camera NAME` (single-v4l2 shortcut), `--list-sources`, `--fake-sources ID[,ID]` |
| Mode | default = interactive (control on); `--no-control` (static), `--idle-timeout SEC`, `--control-port PORT`, `--token` / `--token-env KEY` |
| Destinations | `--dest IP[:PORT]` (repeatable; default key `RX_HOST`), `--broadcast` + `--broadcast-address` (mutually exclusive with `--dest`) |
| Video | `--profile lr|hd|max|custom`, `--bitrate KBPS`, `--gop N`, `--encoder auto|x264enc|nvv4l2h264enc|libx264` |
| Ports / misc | `--port BASE`, `--print-port-map`, `--preview` |

**`camstream rx`**

| Group | Options |
|---|---|
| Control | `--tx-host HOST` (interactive via control; default key `TX_HOST`), `--listen` (static, no control), `--control-port PORT`, `--token` / `--token-env KEY` |
| Selection | prompt by default; `--source ID[,ID]` bypass; `--list-sources` |
| Ports | auto from advertised map (interactive); `--port BASE` / `--source-port ID=PORT`, `--bind ADDR` (static) |
| Output | display default; `--headless`; `--record [TEMPLATE]` (stream-copy MP4, `{source}` placeholder); `--record-dir DIR` or `CAMSTREAM_RECORD_DIR` |

**`camstream relay`**

| Group | Options |
|---|---|
| Core | `--source HOST[:PORT]` (required), `--dest IP[:PORT]` (repeatable, private/loopback only), `--broadcast` + `--broadcast-address` |
| Local | `--bind`, `--port`, `--preview [PORT]` |

### 10.2 Tools subcommands

| Command | Replaces | Notes |
|---|---|---|
| `camstream doctor [--engine ...] [--json]` | `tools/installer` | checks Python deps, ffmpeg binary, GStreamer plugins (`x264enc`, `nvv4l2h264enc`, `tsdemux`), camera access, firewall ports; prints exact apt/winget hints |
| `camstream cameras list|probe|gen|show` | `tools/camera` | enumeration + capability probe + profile generation |
| `camstream speedtest tx|rx|monitor` | `tools/speedtest` | keeps the legacy `VDLT` wire protocol and stdlib-only implementation |
| `camstream udpcheck send|recv` | `tools/udp-test` | one-way loss/throughput without video |

### 10.3 UX verbs (friendly layer over config + runtime)

| Verb | Behavior |
|---|---|
| `camstream setup` | guided wizard; detects cameras, asks role/IP/budget, writes `camera-stream.toml` + `local.env`, runs a short link check |
| `camstream start` | dispatches to `tx`/`rx`/`relay` according to `role` in config |
| `camstream status` | local runtime state, or via control channel (read-only viewer) for remote TX |
| `camstream stop` | sends `stop` over control channel (TX), or stops local instance |

## 11. UX layer

- **Error discipline**: no Python tracebacks reach the user; every failure
  prints one actionable hint (exact install command, flag alternative, or
  doc pointer). `doctor` is the systematic version of the same discipline.
- **Dashboard**: live per-source table (state, fps, bitrate, loss) rendered
  with `rich` — cross-platform including Windows (`rich` is pure Python;
  stdlib `curses` is NOT available on Windows and is therefore banned).
- **Fallbacks**: non-TTY output or `--no-ui` degrades to plain one-line-per-
  second logs. The dashboard is a renderer of runtime status events only.
- **Non-interactive parity**: every prompt has a flag equivalent (`--yes`,
  `--source`, `--role`) so scripts and CI never need a TTY.
- Out of scope for v0.x: full `textual` TUI (later, if operators demand),
  GUI/web (only if GCS becomes a product for non-technical operators).

## 12. Tools layering

```text
     cli (tx / rx / relay)            tools (speedtest / udpcheck)
              |                              |
              +──────────────┬───────────────┘
                 config + contract      <- single source of truth
```

Rule (enforced by a test): `camstream/tools/` imports only `config` and
`contract`. Splitting tools into a separate distribution later therefore costs
one small extraction of `contract+config`, not a refactor. Until a real
consumer appears, tools stay inside the package (no redundancy, one install).

## 13. Target directory structure

```text
camera-stream/
├── pyproject.toml              # package `camstream`; console script `camstream`; extra [ui] -> rich
├── ARCHITECTURE.md             # this file
├── PLAN.md                     # restructure plan, milestones M0..M6
├── tasks/                      # per-milestone task sheets
├── src/camstream/
│   ├── __main__.py
│   ├── cli/                    # argparse tree; global flags; verbs
│   ├── config/                 # loader + precedence + local.env + defaults
│   ├── contract.py             # wire constants, validation, bitrate guard
│   ├── spec.py                 # TxSpec / RxSpec / SourceSpec dataclasses
│   ├── cameras/                # enumerate, probe, profile gen
│   ├── control/                # protocol v2, server, client (shared tx+rx)
│   ├── engines/
│   │   ├── base.py             # Engine protocol, Handle
│   │   ├── gstreamer/          # tx/rx builders; contract tail in one helper
│   │   └── ffmpeg/             # argv builders + subprocess supervision
│   ├── runtime/                # relay forwarder, supervision, stats, logging, error->hint mapping
│   ├── ui/                     # rich dashboard, prompts, wizard
│   └── tools/                  # speedtest, udpcheck (stdlib only; imports config+contract ONLY)
├── config/                     # camera-stream.toml, cameras/*.json, local.env (ignored)
├── scripts/                    # setup-ip.*, firewall notes (device ops, not package runtime)
├── docs/                       # CONTRACT.md, VDLINK.md, cli.md, datasheet
└── tests/                      # unit + loopback integration (fake sources)
```

During migration (M1-M5) the legacy `ffmpeg/`, `gstreamer/`, `tools/`,
`templates/` trees remain in the repo untouched and runnable; they are deleted
only at M6 cutover.

## 14. Retired components

| Legacy | Reason retired |
|---|---|
| PyAV capture/encode loops (`ffmpeg/*/py/tx.py`, `rx.py`) | per-frame Python violates P2/P10; ffmpeg engine becomes subprocess-only |
| `cv2.imshow` preview paths | replaced by engine sinks / `--preview` tee |
| `tools/config/load.{py,sh,ps1}` | one Python config module (P5) |
| 28 `.sh`/`.ps1`/`.cmd` launchers | console entry points from the package (P3) |
| `templates/credential`, `templates/camera` | folded into `config/` (section 9) |
| engine-first doc trees (`ffmpeg/tx/TX.md`, ...) | one doc set per role + `docs/cli.md` |
| `go2`/`thermal` hard-coded ports & names | generic source model + port map (sections 5-6) |
| v1 control `busy`-and-close | read-only viewers (section 8) |

## 15. Verification ladder and test matrix

Ladder (each step gates the next):

```text
fake sources -> loopback 127.0.0.1 -> cross-engine (gst<->ffmpeg)
-> real webcam bench (Windows / Linux) -> Jetson real HW (NVMM) -> VDLINK mesh
```

Acceptance carried over from legacy contract: loopback RX fps > 20 on every
profile; `ffprobe` reports h264 at profile resolution; recording is
stream-copy; relay forwards without decode; TX/RX from different engines
interoperate.

Honest matrix at restructure start (v1 legacy state):

| Path | Windows real | Linux real | Jetson real | Fake/loopback |
|---|---|---|---|---|
| v1 ffmpeg engine | **tested** | untested | untested | tested |
| v1 gstreamer engine | untested | untested | untested | loopback, fake sources only |

Post-cutover status (2026-12-22, tag `v2.0.0-alpha.1`):

| Path | Windows real | Linux real | Jetson real | Fake/loopback (automated) |
|---|---|---|---|---|
| v2 ffmpeg engine | untested | untested (loopback suite green) | untested | tested |
| v2 gstreamer engine | untested | untested (loopback suite green) | untested (NVMM path) | tested |
| v1 (removed at cutover) | tested | untested | untested | tested |

"loopback suite" = the automated test suite (146 passed + 3 skipped:
legacy-interop tests skip once the legacy trees are removed), executed on
Ubuntu 22.04 / Python 3.10 from a **fresh clone** of the cutover commit.
The Windows real-hardware bench and a Jetson NVMM session remain explicit
open items; every claim stays scoped to its cell.

## 16. Decision log

| # | Decision | Rationale digest |
|---|---|---|
| D1 | Single repo; contract is the boundary | 3k LOC system; TX/RX/relay share one wire format; no split until a separate consumer exists |
| D2 | Repo `camera-stream`, package `camstream` | short package/CLI name; folder rename follows GitHub |
| D3 | One binary, subcommands | shared config/contract/protocol; single install |
| D4 | Python = control plane only; frames never in Python | latency/CPU; preserves NVMM zero-copy on Jetson |
| D5 | Engines: gstreamer primary, ffmpeg subprocess fallback; PyAV retired | gst = Jetson HW + control integration; ffmpeg = tested behavior baseline |
| D6 | Config: TOML + cameras JSON + `local.env` | human-editable site config, generated camera profiles, ignored secrets |
| D7 | Generic sources `v4l2|rtp|test`; `go2` is an `rtp` instance | multi-camera generality; robot names out of core |
| D8 | Deterministic port map, advertised via control events | static deployments need no negotiation; interactive RX never guesses |
| D9 | Modes are orthogonal flags, not "modes" | static = config+flags only; interactive = control channel |
| D10 | Relay inside the package, engine-free forwarder | no decode anywhere; one implementation, stdlib sockets |
| D11 | Tools stay in-package with import layering | no contract duplication; split remains a one-afternoon extraction |
| D12 | VDLINK never in code | link replaceability; budget is config data |
| D13 | UX v0.1: wizard + verbs + error hints + `rich` dashboard | cheap, high perceived value; dashboard is renderer-only with `--no-ui` fallback |
| D14 | TUI stack: `rich` (not `curses`) | stdlib curses absent on Windows; rich is pure Python cross-platform |
| D15 | Docs in English; legacy `AGENTS.md`/`PLAN.md` knowledge migrated, not lost | repo convention; PLAN.md pipeline/protocol knowledge converts to docs + automated tests |

## 17. References

- [docs/CONTRACT.md](docs/CONTRACT.md) — wire format (v1 today; v2 at M3)
- [gstreamer/PLAN.md](gstreamer/PLAN.md) — legacy knowledge base: pipeline
  descriptions, control protocol rationale, verification checklist (migrated
  in M3, archived at M6)
- [docs/VDLINK.md](docs/VDLINK.md) — hardware/link setup knowledge
- [PLAN.md](PLAN.md) — milestones; [tasks/](tasks/README.md) — task sheets
