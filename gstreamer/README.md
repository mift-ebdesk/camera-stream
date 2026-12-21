# GStreamer engine

The GStreamer engine is under active development. The TX role has an
implemented Linux pipeline and TCP control server, with loopback verification
recorded in [`PLAN.md`](PLAN.md). RX and relay implementations, ROS 2
integration, and cross-engine interoperability tests remain future work.

## Layout

```text
gstreamer/
├── README.md
├── PLAN.md
├── tx/       # implemented TX; guide in tx/README.md
├── rx/       # planned receive, display, and record pipeline
└── relay/    # planned MPEG-TS/UDP forwarding
```

All roles must follow [`docs/CONTRACT.md`](../docs/CONTRACT.md): H.264
`yuv420p`, no audio, no B-frames, MPEG-TS over UDP, 1316-byte datagrams,
default media port `1234`, and a keyframe every second. TX currently provides
Go2 RTP/H.264 passthrough and local V4L2 thermal encoding. Its implementation,
verification record, and untested hardware/network paths are documented in
[`tx/README.md`](tx/README.md) and [`PLAN.md`](PLAN.md).

## Remaining work

- Implement GStreamer RX and relay roles.
- Add ROS 2 packaging, launch files, and nodes where needed.
- Add automated FFmpeg/GStreamer interoperability coverage.
- Validate TX on Jetson with the hardware encoder, real thermal camera, and
  Go2 multicast stream; validate broadcast on the VDLINK mesh.

The TX hardware example and Jetson encoder path are not claimed as tested.
