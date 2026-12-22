# GStreamer TX Plan and Knowledge Base

> NOTE (2026-12, restructure): this document is the legacy knowledge base the
> v2 gstreamer engine was ported from. Pipeline descriptions now live in
> `src/camstream/engines/gstreamer/tx.py`, the control protocol v2 in
> `src/camstream/control/`, and the port-map rule in `docs/CONTRACT.md` v2.
> This file is archived verbatim at the M6 cutover (see PLAN.md).

This document is the working context and implementation record for the GStreamer
TX engine in `gstreamer/tx/`. It replaces the earlier exploratory plan. Code,
comments, logs, and documentation use English.

## Goal

Implement a transmitter on a Jetson Orin Nano that sends selected camera
sources to RX over Ethernet/VDLink as MPEG-TS/H.264 over UDP, following
[`../docs/CONTRACT.md`](../docs/CONTRACT.md).

Sources:

- **go2** — RGB camera of the Unitree Go2, received by the Jetson as RTP/H.264
  multicast from the robot (`230.1.1.1:1720` by default). It is repackaged
  into MPEG-TS without decoding or re-encoding.
- **thermal** — local USB thermal camera on the Jetson (V4L2 capture), encoded
  to H.264 by TX.

TX starts in `IDLE` and sends video only after an RX selects `go2`, `thermal`,
or `both` over a separate two-way control channel. The GStreamer RX is planned
to provide that selection workflow, then receive the selected UDP streams.
Relay on the Raspberry Pi remains a separate component.

## Knowledge: how the Go2 camera is available

Verified from `/home/ubuntu/Projects/UnitreeGo2/sdk_ws`:

- `src/go2_controller/src/go2_gstreamer.cpp` does **not** subscribe to a ROS 2
  image topic. It opens an OpenCV `CAP_GSTREAMER` pipeline that receives RTP/
  H.264 multicast at `230.1.1.1:1720` on `enP8p1s0`:

  ```text
  udpsrc address=230.1.1.1 port=1720 multicast-iface=enP8p1s0 buffer-size=524288
    ! application/x-rtp,media=video,clock-rate=90000,encoding-name=H264,payload=96
    ! rtpjitterbuffer latency=10 drop-on-latency=true
    ! rtph264depay ! h264parse ! nvv4l2decoder ! nvvidconv ! videoconvert
    ! video/x-raw,format=BGR ! appsink drop=true max-buffers=1
  ```

  It decodes the stream, resizes to 480x270, JPEG-encodes at 20 fps, and
  publishes `/frontcamera/compressed` only because other Go2 nodes need that
  ROS topic.
- The robot's native DDS topic `/frontvideostream` uses
  `unitree_go/msg/Go2FrontVideoData` (`uint64 time_frame`,
  `uint8[] video720p`, `video360p`, `video180p`), so its payload is already
  H.264 in three resolutions. Subscribing to it would require ROS 2/DDS.
- `NATIVE-TOPICS.md` lists the DDS topic and the multicast alternative.

Decision for TX: use the RTP/H.264 multicast path directly in GStreamer. It
needs no ROS 2, no template, and no decode/encode. `/frontvideostream` is a
deferred fallback only if multicast is unavailable in the deployment network.
`go2_gstreamer` is not a dependency.

## Settled decisions

| Topic | Decision |
|---|---|
| Naming | Robot source id is `go2` (never `rgb`) in code, CLI, protocol, logs, docs |
| Media transport | UDP MPEG-TS per source; not MPTS, not RTP output |
| Contract | H.264 `yuv420p`, no audio, no B-frames, keyframe every 1 s, MPEG-TS/UDP, 1316-byte datagrams, video only |
| Ports | go2 video UDP `1234`, thermal video UDP `1235`, control TCP `1236` |
| Control protocol | TCP, one UTF-8 JSON object per line |
| Initial state | `IDLE` (no media pipeline active) |
| Control loss | Keep pipelines for 5 s grace (`--idle-timeout`), then stop to `IDLE` |
| Multi-RX | One active controller; other connections get `busy` and are closed |
| Stack | Python 3 + GStreamer via PyGObject (`python3-gi`); no `rclpy` |
| Pipelines | One `Gst.Pipeline` per active source; one engine |
| Multi-unicast | One encode, `tee` + `queue` + `udpsink` per destination |
| Broadcast | One `udpsink` to the broadcast address; mutually exclusive with `--dest` |
| Templates | Local cameras only (thermal/USB webcam) via `templates/camera/*.json` and `tools/config/load.py`; go2 is CLI flags only |
| Shared config | `tools/config/load.py` schema is unchanged |

Port conflict workaround (required in docs and tests):

- Existing FFmpeg RX with `--record` + display binds `port + 1` locally; RX
  listening go2 on `1234` uses local UDP `1235`. When thermal RX (`1235`) runs
  on the same host, RX go2 display+record must use another port such as
  `--port 1238`.
- FFmpeg relay preview defaults to `1235`; on the same host use another
  `--preview-port`.

## Architecture

```text
gstreamer/tx/
├── README.md                 # how-to; Purpose/Prerequisites/Steps/Verification/Troubleshooting
├── cli/tx.sh                 # only public entry point; resolves paths from BASH_SOURCE
└── py/
    ├── tx.py                 # CLI parsing, wiring, main loop
    ├── core/
    │   ├── config.py         # destination/profile/credential resolution
    │   ├── pipeline.py       # description builder and Gst pipeline assembly
    │   └── state.py          # IDLE/STREAMING state, per-source runtime, grace timer
    ├── control/
    │   ├── protocol.py       # JSON-line schema, command validation
    │   └── server.py         # TCP listener, single-controller policy
    └── sources/
        ├── base.py           # Source interface
        ├── rtp_h264.py       # go2: RTP multicast ingress, passthrough
        ├── v4l2.py           # thermal: V4L2 capture + H.264 encoder
        └── fake.py           # videotestsrc source for verification without hardware
```

RX layout:

```text
gstreamer/rx/
├── README.md                 # how-to; Purpose/Prerequisites/Steps/Verification/Troubleshooting
├── cli/rx.sh                 # only public entry point; resolves paths from BASH_SOURCE
└── py/
    ├── rx.py                 # CLI, interactive source selection, main loop
    ├── core/
    │   ├── config.py         # TX endpoint, source ports, bind, and recording options
    │   ├── pipeline.py       # per-source MPEG-TS/H.264 receive pipeline descriptions
    │   └── state.py          # selected stream lifecycle and bus/error handling
    └── control/
        ├── client.py         # TCP JSON-lines connection to TX and command handling
        └── protocol.py       # RX-side validation of TX control events
```

RX rules:

- Only `cli/rx.sh` is a public entry point; Python modules have no `main()`.
- The user selects `go2`, `thermal`, or `both` in the RX CLI. RX connects to TX
  control TCP, reads `ready`, presents only the sources listed as configured,
  and sends `select`. An explicit CLI selection can bypass the interactive
  prompt for automation.
- RX does not start media receive pipelines until TX confirms selection via
  `status` with the requested source(s) active. It then receives each selected
  source from its corresponding UDP port (`go2=1234`, `thermal=1235` by
  default). TX host and control port are configurable; media bind address and
  per-source ports are configurable for multiple RX instances and conflicts.
- `both` uses one receive pipeline per source. A missing source or TX startup
  error is reported for that source while any successfully selected source
  continues.
- Receive pipelines demux MPEG-TS and decode H.264 with GStreamer. Display is
  the default; headless mode consumes and reports stream status without a
  window. Optional MP4 recording uses a GStreamer parser/muxer path and does
  not re-encode H.264.
- RX owns the control connection. On normal exit it sends `stop`, stops local
  pipelines, and closes the TCP connection. Unexpected disconnect/error stops
  local pipelines and reports a useful error; TX's existing disconnect grace
  behavior remains authoritative for TX shutdown.
- Control authentication follows TX: if a token is configured, RX sends
  `hello` before selection. RX must handle `busy`, `unauthorized`, malformed
  events, control loss, and per-source `source_unavailable`/`source_error`.
- Keep the FFmpeg RX port-conflict workaround documented and configurable:
  its display+record path can bind `port + 1` locally, colliding with thermal
  port `1235` when Go2 uses `1234`. GStreamer RX recording must bind only its
  own chosen ports and clean them up on exit.
- No control protocol changes are planned for this slice. RX uses the
  existing `hello`, `select`, `stop`, `status`, `ping` commands and
  `ready`/`status`/`error`/`pong` events.
- No global dependency changes. Use system GStreamer/PyGObject elements and
  document any additional plugin prerequisites in the RX guide.

Rules:

- Only `cli/tx.sh` is an entry point; submodules have no `main()`.
- Each source produces an H.264 stream (description ends at `h264parse`).
- `core/pipeline.py` owns the contract tail: `mpegtsmux alignment=7` (7 x 188 =
  1316-byte TS datagrams, matching `pkt_size=1316`) and `udpsink` with
  `sync=false`, including `tee` duplication for multiple unicast targets.
- One responsibility per file.
- No global dependency changes; PyGObject/GStreamer are system prerequisites
  documented in the TX guide and `gstreamer/README.md`.

### Pipeline descriptions

go2 (passthrough):

```text
udpsrc address=230.1.1.1 port=1720 [multicast-iface=IFACE] buffer-size=524288
  ! application/x-rtp,media=video,clock-rate=90000,encoding-name=H264,payload=96
  ! rtpjitterbuffer latency=10 drop-on-latency=true
  ! rtph264depay
  ! h264parse config-interval=1
  ! mpegtsmux alignment=7
  ! udpsink host=... port=1234 sync=false
```

thermal (x264 software encoder; verified path on Linux):

```text
v4l2src device="<template device>"
  ! video/x-raw,width=<capture.width>,height=<capture.height>,framerate=<fps>/1
  ! videoconvert ! videoscale
  ! video/x-raw,width=<output.width>,height=<output.height>,format=I420
  ! x264enc tune=zerolatency speed-preset=veryfast bframes=0
            key-int-max=<gop> bitrate=<bitrate_kbps>
  ! video/x-h264,stream-format=byte-stream,alignment=au
  ! h264parse config-interval=1
  ! mpegtsmux alignment=7
  ! udpsink host=... port=1235 sync=false
```

thermal hardware variant (`--thermal-encoder nvv4l2h264enc` or `auto` when the
element exists): `videoconvert ! videoscale ! ... I420 ! nvvidconv !
video/x-raw(memory:NVMM),format=NV12 ! nvv4l2h264enc bitrate=<bps>
iframeinterval=<gop> insert-sps-pps=true enable-max-performance=true`, then
`h264parse`. This path is **untested** (no Jetson in the implementation
environment) and must be verified before being claimed supported.

`auto` selects `nvv4l2h264enc` when both `nvvidconv` and `nvv4l2h264enc` are
available, otherwise `x264enc`.

### Configuration and CLI

- Thermal: `--camera NAME` resolves `templates/camera/NAME.json` via
  `tools/config/load.py`; `--profile` selects a profile; `--bitrate` (kbps)
  and `--gop` override with `0` meaning follow the template.
- go2: `--go2-address` (default `230.1.1.1`), `--go2-source-port` (default
  `1720`), `--go2-interface` (optional), `--go2-latency-ms` (default `10`).
- Ports: `--port` (go2 output, default `1234`), `--thermal-port` (default
  `--port + 1`), `--control-port` (default `1236`).
- Destinations: `--dest IP[:PORT]` repeatable/comma-separated or
  `--broadcast` + `--broadcast-address`. Credential keys (for example
  `RX_HOST`, `BROADCAST_ADDRESS`) resolve through `ips.env`; default `--dest`
  is `RX_HOST` when present; private IPs are never stored in code.
  With two active streams, an explicit per-destination port P sends go2 to P
  and thermal to P+1; without an explicit port the configured source ports
  apply.
- Total bitrate warning above 24 Mbps (bitrate x unicast destinations) for
  the thermal stream; go2 bitrate is not controlled by TX.
- `--fake-sources go2,thermal` replaces the named sources with `videotestsrc`
  for verification without hardware.
- `--idle-timeout SECONDS` (default `5`), `--token` (optional, resolved via
  credentials/loader if given), `--dry-run`.
- `--dry-run` prints the plan (sources, ports, destinations, pipeline
  descriptions) without opening cameras, RTP sockets, or the control port.
- `--broadcast` and `--dest` cannot be combined; invalid ports/profiles/
  options exit non-zero with actionable messages.

### Control protocol

TCP, one JSON object per line, UTF-8.

```jsonc
// RX -> TX
{"cmd":"hello","token":"..."}
{"cmd":"select","sources":["go2"]}          // "go2", "thermal", or both
{"cmd":"stop"}
{"cmd":"status"}
{"cmd":"ping"}

// TX -> RX
{"event":"ready","sources":["go2","thermal"],"state":"idle"}
{"event":"status","state":"streaming","active":["go2"],"streams":{...}}
{"event":"pong"}
{"event":"error","code":"...","message":"...","source":"thermal"}
```

Behaviour:

- On connect TX sends `ready`. If `--token` is set, commands other than `hello`
  are rejected with `unauthorized` until `hello` presents the token.
- Invalid JSON or commands return `error` with a `code`; the connection stays
  open (except invalid token, which closes).
- `select` starts newly requested sources and stops unrequested active sources
  with controlled `NULL` shutdown. Missing/unconfigured sources return
  `source_unavailable`; a failing source returns `source_error`; other
  requested sources still start. A `status` event follows.
- Per-source status: `idle | starting | streaming | error`. Top-level state is
  `idle` when nothing is streaming, otherwise `streaming`.
- One active controller: a second connection receives
  `{"event":"error","code":"busy",...}` and is closed.
- On disconnect with active streams, TX waits `--idle-timeout` seconds, then
  stops all sources and returns to `IDLE`. A new controller cancels the timer.
- Pipeline bus errors/EOS mark the source `error`, stop that pipeline, and
  send `error` + `status` events to the controller.

## Implementation slices (status)

- [x] Rewrite plan/knowledge (this file).
- [x] Slice 1/2 code: thermal + go2 + fake sources, pipeline builder, CLI,
      dry-run, multi-unicast tee, broadcast, loopback verification with FFmpeg
      and Python UDP receiver.
- [x] Slice 3/4 code: TCP control server, IDLE state machine, single
      controller, grace timeout, `select` go2/thermal/both with runtime
      start/stop; verified with fake sources on loopback.
- [x] Slice 5 docs: `gstreamer/tx/README.md`, `gstreamer/README.md`,
      `gstreamer/AGENTS.md`, and local-camera-only note in
      `templates/camera/README.md`.
- [x] RX slice 1 implementation: interactive/CLI source selection, TX control
      client, and per-source MPEG-TS receive/display pipelines in `gstreamer/rx/`.
- [x] RX slice 2 implementation: headless mode, optional stream-copy MP4
      recording, and RX documentation. RX runtime and interoperability
      checks have begun; cross-engine, display, and recording checks remain
      pending.

## Verification performed (loopback only)

Environment: Ubuntu Linux x86_64 container, GStreamer 1.24 CLI/PyGObject
present, `x264enc` present, `nvv4l2h264enc` absent (not Jetson). FFmpeg and
ffprobe present. No physical camera or Go2 robot attached.

- `--dry-run` prints go2/thermal plans, defaults, and destinations.
- Fake go2 source via control channel: UDP receiver gets 1316-byte MPEG-TS
  datagrams (0x47 at every 188-byte boundary); `ffmpeg` receives and records
  H.264, `ffprobe` reports `h264` at expected resolution.
- `select thermal` with no template returns `source_unavailable`, then send
  status; `stop` returns idle; disconnect grace stops stream.
- Second TCP controller gets `busy`; invalid commands return error.
- go2 and thermal pipeline descriptions parse via `Gst.parse_launch` without
  hardware; broadcast send to loopback broadcast address verified with a
  Python receiver (GStreamer `udpsink` has no `broadcast` property; sending to
  a broadcast host works).
- Pipelines verified with `x264enc`.
- RX `udpsrc` caps were corrected to `video/mpegts,systemstream=true` to match
  the installed `tsdemux` sink caps. Loopback with fake TX sources verified
  RX selection and headless receive for Go2, thermal, and both concurrently;
  each stream reported approximately 27-28 buffers/s after startup. RX sent
  `stop` on exit and TX logged the requested sources stopping cleanly.

## Open items / untested paths

- Real Jetson `nvv4l2h264enc` path (properties/negotiation) is untested.
- Real thermal USB camera capture and exact format negotiation are untested.
- Real Go2 RTP multicast reachability/interface on Jetson is untested; the
  stream must be probed for contract compliance (B-frames, keyframe interval,
  `yuv420p`). If non-compliant, re-encoding is a separate decision.
- Broadcast across the real VDLINK mesh is untested; use multi-unicast if it
  fails.
- GStreamer RX headless loopback has been checked for Go2, thermal, and both
  using fake sources. Display, MP4 recording, and cross-engine acceptance
  checks remain untested. Relay forwarding and control routing through the
  Raspberry Pi are not yet implemented.
- `/frontvideostream` ROS 2 subscription is a deferred fallback only.

## GStreamer RX implementation plan

### User workflow

1. RX connects to the configured TX host/control port and receives `ready`.
2. RX displays configured sources (`go2`, `thermal`) and prompts the user to
   choose `go2`, `thermal`, or `both`. `--source` provides the same selection
   without a prompt for scripts; `--list-sources` may be used to inspect
   availability and exit without selecting.
3. If TX uses a token, RX authenticates with `hello`. RX sends `select` and
   waits for the resulting `status`/`error` events before starting local media
   pipelines. Unavailable or failed sources are shown clearly; successful
   requested sources continue.
4. RX displays each selected source in its own titled window. `q` or ESC stops
   RX. Headless mode skips windows and prints per-source receive/fps status.
5. On normal exit RX sends `stop`, sets all receive pipelines to `NULL`,
   releases windows/files, and closes control. On control loss it stops local
   receive pipelines and exits with a useful error. TX's own grace timer
   handles TX cleanup if the connection is lost.

### CLI and media behavior

- `--tx-host` defaults to `TX_HOST` from shared credentials; `--control-port`
  defaults to `1236`. `--bind` defaults to `0.0.0.0` and applies to all
  receive UDP sockets. Source ports default to Go2 `1234` and thermal `1235`;
  expose `--go2-port` and `--thermal-port` to avoid local conflicts.
- Implement display as default, `--headless`, and optional `--record` with a
  path template that distinguishes sources (for example `{source}`) when
  `both` is selected. Record H.264 by stream copy into MP4; do not encode.
  Reject ambiguous recording paths for `both` with an actionable message.
- Use a separate GStreamer receive pipeline per source: `udpsrc` with
  `buffer-size`/MPEG-TS caps, `tsdemux`, H.264 parser/decoder, and either
  display, headless sink, or parser + MP4 muxer + file sink. Make sinks
  non-blocking as appropriate so one selected stream cannot stall the other.
- Resolve TX credentials through `tools/config/load.py`; do not add private
  addresses to code. Do not change the shared config schema or TX protocol.
- Keep RX as one controller because TX permits one active control connection.
  Document `busy` and tell the user to close the other RX controller.

### Acceptance and verification

- `--help`, source listing, interactive selection, and `--source go2|thermal|both`
  work; selections absent from `ready.sources` fail before media startup with
  a clear message.
- With TX fake sources on loopback, selecting `go2` receives only UDP `1234`,
  `thermal` only `1235`, and `both` receives both. Verify decoded video and
  fps above 20 for each active source; verify `q`/ESC and Ctrl+C cleanly stop
  the pipelines and send `stop`.
- Test TX errors: `busy`, `unauthorized`, source unavailable, source pipeline
  failure, malformed/control disconnect, and stop without leaving sockets or
  child processes behind.
- Record each source to MP4 and verify `ffprobe` reports H.264, expected
  dimensions, and nonzero duration. For `both`, verify distinct output files.
- Verify cross-engine path: GStreamer TX fake source to GStreamer RX and to
  FFmpeg RX; GStreamer RX must also receive FFmpeg TX on loopback.
- Test only loopback `127.0.0.1`; do not change real IPs, firewalls, DNS, or
  VDLINK settings. Hardware and mesh validation remains a separate step.
