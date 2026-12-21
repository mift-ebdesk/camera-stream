# GStreamer engine

This directory is a placeholder for a future GStreamer engine. There is no implementation yet; only the `tx/`, `rx/`, and `relay/` folder skeleton exists.

## Planned layout

```text
gstreamer/
├── README.md
├── tx/       # camera capture and transmit pipeline
├── rx/       # receive, display, and record pipeline
└── relay/    # MPEG-TS/UDP forwarding
```

The implementation must follow [`docs/CONTRACT.md`](../docs/CONTRACT.md): H.264 `yuv420p`, no audio, no B-frames, MPEG-TS over UDP, `pkt_size=1316`, default port `1234`, and a keyframe every second.

## Appendix: untested Jetson TX pipeline

The pipeline below is a starting point for a Jetson TX. It has not been tested and is not a supported path yet.

```sh
gst-launch-1.0 v4l2src device=/dev/video0 ! \
  video/x-raw,width=1280,height=720,framerate=30/1 ! \
  nvvidconv ! nvv4l2h264enc bitrate=3000000 insert-sps-pps=true iframeinterval=30 ! \
  h264parse config-interval=1 ! mpegtsmux ! \
  udpsink host=<RX_HOST> port=1234 sync=false
```

Replace `<RX_HOST>` with the `RX_HOST` value from `templates/credential/ips.env`.
