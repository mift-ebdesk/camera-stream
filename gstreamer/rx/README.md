# GStreamer RX

GStreamer RX connects to a GStreamer TX control channel, lets the user choose
`go2`, `thermal`, or both, then receives the selected MPEG-TS/H.264 UDP
streams. It follows the shared [stream contract](../../docs/CONTRACT.md).

## Purpose

RX is the controller for TX's source selection. It opens local media receiver
pipelines only after TX reports the selected sources active. Each source uses
its own UDP port and pipeline.

## Prerequisites

- Linux with Python 3, GStreamer, and PyGObject (`python3-gi`).
- GStreamer elements `tsdemux`, `h264parse`, an H.264 decoder, and
  `autovideosink` for display. MP4 recording also requires `mp4mux`.
- TX control TCP port `1236` and selected UDP media ports reachable from RX.
- `TX_HOST` in `templates/credential/ips.env`, or pass `--tx-host`.

## Steps

Start TX on the Jetson with the laptop address as destination. Use fake source
for an initial network test without a camera:

```sh
gstreamer/tx/cli/tx.sh --dest RX_HOST --fake-sources go2,thermal
```

On the laptop, run RX and choose from the sources configured on TX:

```sh
gstreamer/rx/cli/rx.sh --tx-host TX_HOST
```

RX asks for `go2`, `thermal`, or `both`. The command below skips the prompt:

```sh
gstreamer/rx/cli/rx.sh --tx-host TX_HOST --source go2
gstreamer/rx/cli/rx.sh --tx-host TX_HOST --source thermal --headless
gstreamer/rx/cli/rx.sh --tx-host TX_HOST --source both
```

Default media ports are Go2 `1234` and thermal `1235`; default control port is
TCP `1236`. Change them with `--go2-port`, `--thermal-port`, and
`--control-port` when ports conflict. Use `--bind 0.0.0.0` for broadcast or a
specific local address otherwise.

To inspect TX-configured sources without selecting a stream:

```sh
gstreamer/rx/cli/rx.sh --tx-host TX_HOST --list-sources
```

Recording copies the H.264 stream into MP4 without re-encoding. For both
sources, the path must contain `{source}` so the files are distinct:

```sh
gstreamer/rx/cli/rx.sh --tx-host TX_HOST --source go2 --record go2.mp4
gstreamer/rx/cli/rx.sh --tx-host TX_HOST --source both --record 'capture-{source}.mp4'
```

If TX has a control token configured, provide the same token or credential key
with `--token`. Press `q`, ESC, or Ctrl+C in the RX terminal to stop. RX sends
`stop` to TX when it exits normally.

## Verification

On loopback, run GStreamer TX fake sources and select them through RX:

```sh
gstreamer/tx/cli/tx.sh --dest 127.0.0.1 --fake-sources go2,thermal
gstreamer/rx/cli/rx.sh --tx-host 127.0.0.1 --source go2 --headless
```

Repeat with `thermal` and `both`. Headless RX prints per-source buffer rate.
For recording, inspect the result with:

```sh
ffprobe -v error -show_entries stream=codec_name,width,height -show_entries format=duration -of default=nw=1 go2.mp4
```

Use only loopback for development verification. Target camera, Jetson, and
VDLINK behavior requires separate hardware testing.

## Troubleshooting

| Symptom | Solution |
|---|---|
| TX host is missing | Pass `--tx-host` or configure `TX_HOST` in `templates/credential/ips.env`. |
| Requested source is unavailable | Check TX's configured sources and pass only a source listed by `ready`. |
| TX reports `busy` | Close the other RX control client before connecting. |
| No video | Check that TX reports the source active, UDP ports match, and the local firewall allows UDP. |
| No window opens | Install a GStreamer video sink plugin or use `--headless`. |
| MP4 muxer is missing | Install the GStreamer plugin package that provides `mp4mux`. |
| Both recording paths are ambiguous | Include `{source}` in the `--record` path. |
| RX exits after control loss | Restore the control network and restart RX; RX stops local pipelines when TX control disconnects. |
