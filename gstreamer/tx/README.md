# GStreamer TX

The GStreamer TX engine sends selected camera sources as H.264 in MPEG-TS over
UDP. It follows the shared [stream contract](../../docs/CONTRACT.md). The Go2
camera is received as RTP/H.264 and repackaged without decoding; a local USB
camera is captured with V4L2 and encoded to H.264.

## Purpose

TX starts in `IDLE`. An RX controller selects `go2`, `thermal`, or both through
the TCP control channel before TX starts the corresponding media pipelines.
Video outputs use separate UDP ports; control uses TCP.

## Prerequisites

- Linux with Python 3, GStreamer, and PyGObject (`python3-gi`).
- For the software thermal path: GStreamer `x264enc` and V4L2 support.
- For Go2: network access to the robot's RTP/H.264 multicast stream.
- For thermal: a configured local camera template in `templates/camera/`.
- Jetson `nvv4l2h264enc` is an untested hardware path; see the limitations
  below before relying on it.

## Steps

Print the resolved configuration and pipeline descriptions without opening
media or control sockets:

```sh
gstreamer/tx/cli/tx.sh --dry-run --dest 127.0.0.1
gstreamer/tx/cli/tx.sh --dry-run --dest 127.0.0.1 --camera CAMERA_NAME
```

Start TX with an RX destination (or configure `RX_HOST` in
`templates/credential/ips.env`):

```sh
gstreamer/tx/cli/tx.sh --dest RX_HOST
gstreamer/tx/cli/tx.sh --dest RX_HOST --camera CAMERA_NAME
```

The defaults are Go2 video UDP port `1234`, thermal video UDP port `1235`, and
control TCP port `1236`. Use `--dest IP[:PORT]` more than once or with
comma-separated endpoints for multi-unicast. Use `--broadcast` with
`--broadcast-address` for broadcast; these modes cannot be combined. Thermal
profile, bitrate, GOP, encoder, Go2 multicast settings, token, and idle grace
period can be configured with the corresponding CLI options shown by
`gstreamer/tx/cli/tx.sh --help`.

The control client connects to TCP port `1236`, reads the `ready` event, then
sends one JSON object per line. For example:

```json
{"cmd":"select","sources":["go2"]}
{"cmd":"status"}
{"cmd":"stop"}
```

If a token is configured, send `{"cmd":"hello","token":"..."}` before
other commands. A controller disconnect leaves active streams running for five
seconds by default, then TX returns to `IDLE`.

When FFmpeg RX records while displaying Go2 on the same host, its local
forwarding socket can occupy port `1235`; set the RX Go2 port to another value
(for example `1238`) when also receiving thermal on `1235`. FFmpeg relay preview
also defaults to `1235`; change `--preview-port` if it conflicts.

## Verification

On a Linux host with GStreamer, FFmpeg, and ffprobe installed, test the
control/state and media path on loopback without camera hardware:

```sh
gstreamer/tx/cli/tx.sh --dest 127.0.0.1 --fake-sources go2,thermal
```

Connect a TCP JSON-lines client to `127.0.0.1:1236`, select `go2` or
`thermal`, and verify that MPEG-TS arrives at `127.0.0.1:1234` or
`127.0.0.1:1235`. The implementation plan records the loopback verification
performed during development in [`../PLAN.md`](../PLAN.md).

## Troubleshooting

| Symptom | Solution |
|---|---|
| `x264enc` is missing | Install the GStreamer bad/ugly plugin package for the distribution, or use a supported Jetson encoder after validating that path. |
| Thermal source is unavailable | Pass `--camera NAME` for a valid local camera template. |
| Go2 has no video | Check multicast reachability, `--go2-interface`, address, and source port on the Jetson network. |
| Control port cannot bind | Check that TCP `1236` is free or select another `--control-port`. |
| Broadcast does not cross the mesh | Use multi-unicast destinations instead. |

## Untested paths

Loopback verification does not establish support on target hardware or the
VDLINK mesh. Jetson hardware encoding, real V4L2 camera negotiation, Go2
multicast reachability and stream contract compliance, and mesh broadcast
remain unverified. The RX control client and Raspberry Pi control forwarding
are separate work. See [`../PLAN.md`](../PLAN.md) for the full status.
