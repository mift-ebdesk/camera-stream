# CAMERA-STREAMER

A standalone project for one-way webcam video streaming over IP. It captures video on a TX-host, encodes it as H.264 in MPEG-TS, sends it over UDP, and displays/records it on an RX-host.
The primary target link is the VDLINK COFDM 30 km pair (VSK030), but the software works over any transparent IP/UDP path with sufficient throughput.

## Project pipeline

```text
TX-host
  Webcam
    -> capture (FFmpeg or PyAV)
    -> H.264 encode (libx264)
    -> MPEG-TS mux
    -> UDP (default port 1234)
         |
         v
  Ethernet Path
  (direct cable, or VDLINK COFDM pair / other transparent Layer 2 link)
         |
         v
RX-host
  UDP (port 1234)
    -> MPEG-TS demux
    -> H.264 decode
    -> display (ffplay or OpenCV)
    -> optional MP4 recording (stream copy, no re-encode)

Optional Relay:
  TX host A --MPEG-TS/UDP--> Relay host B --MPEG-TS/UDP--> RX host C
                                  \-> optional local preview (ffplay)
```

- Transport is MPEG-TS over plain UDP, not RTSP, RTP, or WebRTC.
- Implemented engines: FFmpeg CLI and Python/PyAV.
- GStreamer support is planned.
- Recording on RX uses MP4 stream copy without re-encoding.
- Relay forwards MPEG-TS/UDP packets unchanged and supports an optional local preview.

## Project navigation

| Goal | Start here |
|---|---|
| Prepare TX and RX hardware | [`docs/VDLINK.md`](docs/VDLINK.md) |
| Configure local IP credentials | [`templates/credential/README.md`](templates/credential/README.md) |
| Configure camera profiles | [`templates/camera/README.md`](templates/camera/README.md), [`tools/camera/README.md`](tools/camera/README.md) |
| Install dependencies | [`tools/installer/README.md`](tools/installer/README.md) |
| Configure IP addresses and firewall | [`tools/setup/README.md`](tools/setup/README.md), [`tools/firewall/FIREWALL.md`](tools/firewall/FIREWALL.md) |
| Send video from a webcam | [`ffmpeg/tx/TX.md`](ffmpeg/tx/TX.md) |
| Receive, display, or record video | [`ffmpeg/rx/RX.md`](ffmpeg/rx/RX.md) |
| Forward video through a relay host | [`ffmpeg/relay/RELAY.md`](ffmpeg/relay/RELAY.md) |
| Test the link without video | [`tools/udp-test/README.md`](tools/udp-test/README.md), [`tools/speedtest/README.md`](tools/speedtest/README.md) |
| Read the stream and port contract | [`docs/CONTRACT.md`](docs/CONTRACT.md) |
| Check the GStreamer plan | [`gstreamer/README.md`](gstreamer/README.md) |

## Project structure

```text
camera-streamer/
├── templates/
│   ├── credential/        # local IP credentials (ips.env is git-ignored)
│   └── camera/            # committed per-camera JSON profiles
├── docs/                  # hardware setup, stream contract, datasheet
├── ffmpeg/                # implemented engine
│   ├── tx/                # webcam capture, encode, send
│   ├── rx/                # receive, display, record
│   └── relay/             # MPEG-TS/UDP forwarding
├── gstreamer/             # planned engine
│   ├── tx/
│   ├── rx/
│   └── relay/
└── tools/                 # support tools
    ├── config/            # shared credential and camera profile loaders
    ├── camera/            # camera detection, probing, profile generation
    ├── installer/         # dependency installation
    ├── setup/             # IP setup
    ├── firewall/          # firewall setup
    ├── udp-test/          # one-way UDP link test
    └── speedtest/         # throughput test and monitor
```

## IP credentials

Device IP addresses are stored only in `templates/credential/ips.env`, which is ignored by Git. Copy the committed example file and fill in your own values:

```sh
cp templates/credential/ips.example.env templates/credential/ips.env
```

Scripts accept credential keys in place of IP arguments, for example `tx.cmd --dest RX_HOST`, and use the same keys as defaults when an IP option is omitted. A literal IP can still be passed to override the file. See [`templates/credential/README.md`](templates/credential/README.md) for the key list and rules.

## Camera profiles

Each camera is described by `templates/camera/<NAME>.json` with per-OS device entries, a `default_profile`, and profiles such as `lr`, `hd`, `max`, and `custom`. Use `tools/camera/camera.cmd` or `tools/camera/camera.sh` to detect cameras, probe supported modes, and generate a profile, then pass `--camera NAME` to TX. Without a camera JSON, TX keeps built-in `lr` and `hd` profiles. See [`templates/camera/README.md`](templates/camera/README.md) and [`tools/camera/README.md`](tools/camera/README.md).

## First-time setup

1. Complete the hardware checklist in [`docs/VDLINK.md`](docs/VDLINK.md).
2. Create `templates/credential/ips.env` from [`templates/credential/ips.example.env`](templates/credential/ips.example.env) and fill in the real IP addresses.
3. Install FFmpeg and any required Python packages using [`tools/installer/README.md`](tools/installer/README.md).
4. Configure both host IP addresses and allow UDP `1234` using [`tools/setup/README.md`](tools/setup/README.md) and [`tools/firewall/FIREWALL.md`](tools/firewall/FIREWALL.md).
5. Optionally create a camera profile with `tools/camera/camera.cmd` or `tools/camera/camera.sh`; see [`templates/camera/README.md`](templates/camera/README.md).
6. Verify the link with `ping` and [`tools/udp-test/README.md`](tools/udp-test/README.md); run the local loopback check first if the radio modules are not ready.
7. Start the RX process, then start the TX process.

## Hardware requirements

### Minimum

| Item | Requirement | Notes |
|---|---|---|
| Hosts | 2 | One TX host with a webcam and one RX host for display or headless recording; laptop, PC, or Jetson |
| Camera | 1 | Webcam connected to the TX host |
| Network | Ethernet path | Direct cable for bench tests, or a transparent Layer 2 radio link |
| Throughput | At least the selected stream bitrate | Default profile is 3 Mbps; VDLINK supports up to 24 Mbps per node |

### Optional

| Item | Purpose |
|---|---|
| VDLINK COFDM 30 km pair (VSK030) | Target long-range radio link |
| Other transparent Layer 2/IP radio link | Any link that preserves UDP and provides sufficient throughput |
| Third host | Relay and optional preview |
| Linux/Jetson host | Scripts are available but not yet validated on real hardware |

## Further development

- Implement the GStreamer engine for TX, RX, and relay following [`docs/CONTRACT.md`](docs/CONTRACT.md).
- Add ROS 2 integration on the GStreamer path, including packaging, launch files, and nodes.
- Add automated FFmpeg ↔ GStreamer interoperability tests.
- Validate Linux and Jetson targets, including hardware-accelerated encoding.
- Add a speedtest result writer that stores reports in `tools/speedtest/result/`.
- Validate VDLINK mesh broadcast and multi-node forwarding behavior.
- Evaluate optional transport adapters such as RTSP, RTP, or WebRTC if required by a parent project.

## References

- [VDLINK COFDM 30 km product page at Foxtech](https://www.foxtechuav.com/vdlink-cofdm-30km-long-range-video-data-transmission-system-anti-jamming.html)
- [`docs/vdlink-cofdm-pro-datasheet.pdf`](docs/vdlink-cofdm-pro-datasheet.pdf)
