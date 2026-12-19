# VDLINK-stream

A standalone module for one-way webcam video over a VDLINK COFDM 30 km link (VSK030). It is designed to be vendored into another project as a Git submodule.

## Start here

| Goal | Read |
|---|---|
| Prepare the TX and RX hardware | [`docs/VLINK-TX.md`](docs/VLINK-TX.md), [`docs/VLINK-RX.md`](docs/VLINK-RX.md) |
| Install dependencies | [`tools/installer/README.md`](tools/installer/README.md) |
| Configure IP addresses and firewall | [`tools/setup/README.md`](tools/setup/README.md), [`tools/firewall/FIREWALL.md`](tools/firewall/FIREWALL.md) |
| Send video from a webcam | [`ffmpeg/tx/TX.md`](ffmpeg/tx/TX.md) |
| Receive, display, and record video | [`ffmpeg/rx/RX.md`](ffmpeg/rx/RX.md) |
| Relay video through another laptop | [`ffmpeg/relay/RELAY.md`](ffmpeg/relay/RELAY.md) |
| Test the link without video | [`tools/udp-test/README.md`](tools/udp-test/README.md), [`tools/speedtest/README.md`](tools/speedtest/README.md) |
| Read the stream and port contract | [`docs/STREAM-CONTRACT.md`](docs/STREAM-CONTRACT.md) |
| Check the GStreamer plan | [`gstreamer/README.md`](gstreamer/README.md) |

Suggested first-run order:

1. Prepare the TX and RX hardware.
2. Install FFmpeg and Python dependencies.
3. Configure the laptop IP addresses and firewall.
4. Verify the link with `udp-test`.
5. Start RX, then TX.

## Hardware at a glance

| Device | Role |
|---|---|
| VDLINK COFDM 30 km (VSK030) Air Unit and Ground Unit | Transparent Layer 2 radio link, up to 24 Mbps per node |
| TX laptop | Webcam capture, H.264 encoding, MPEG-TS over UDP |
| RX laptop | MPEG-TS reception, decoding, display, and recording |
| Jetson or Linux host (optional) | Alternative TX or RX platform; scripts are provided but not yet tested on real hardware |

Datasheet: [`docs/vdlink-cofdm-pro-datasheet.pdf`](docs/vdlink-cofdm-pro-datasheet.pdf).

## Repository layout

```text
camera-streamer/
├── docs/       # hardware setup, stream contract, datasheet
├── ffmpeg/     # FFmpeg/PyAV TX, RX, and relay
├── gstreamer/  # planned GStreamer engine
└── tools/      # installer, network setup, firewall, UDP test, speedtest
```

## Using as a submodule

```sh
git submodule add <repository-url> vendor/camera-streamer
git -C vendor/camera-streamer checkout v1.0.0
```

Call entrypoints relative to the parent project, for example `vendor/camera-streamer/ffmpeg/tx/cli/tx.cmd`. All launchers resolve paths from their own location, so they can be called from any working directory. Recordings and speedtest outputs stay inside the module by default; see [`ffmpeg/rx/RX.md`](ffmpeg/rx/RX.md) and [`tools/speedtest/README.md`](tools/speedtest/README.md) for the output directory overrides.

## RF safety

- Fit both antennas before powering the module.
- Do not stack antennas while the module is powered.
- For bench tests, reduce TX power to the minimum and keep several meters between the TX and RX antennas.
- A chip temperature above 94 °C causes the module to restart automatically.
- The 1350–1450 MHz band is not license-free. Confirm that you are allowed to use it at your location.

## References

- [VDLINK COFDM 30 km product page at Foxtech](https://www.foxtechuav.com/vdlink-cofdm-30km-long-range-video-data-transmission-system-anti-jamming.html)
- [`docs/vdlink-cofdm-pro-datasheet.pdf`](docs/vdlink-cofdm-pro-datasheet.pdf)
