# TX FFmpeg

The TX side captures video from a webcam, encodes it as H.264, and sends MPEG-TS over UDP to the RX laptop or relay through the VDLINK module.

## Purpose

Provide two ways to send the same stream:

| Method | Location | Tools |
|---|---|---|
| Command line | `cli/tx.cmd`, `cli/tx.ps1`, `cli/tx.sh` | FFmpeg through a wrapper script |
| Python program | `py/tx.py` | PyAV and OpenCV, with optional `--gui` |

Both methods follow [`docs/STREAM-CONTRACT.md`](../../docs/STREAM-CONTRACT.md). An RX using either method can receive the stream.

## Prerequisites

- Windows uses PowerShell 5.1 or newer; FFmpeg must be on `PATH` (`winget install Gyan.FFmpeg`).
- For Python: Python 3.10+ and the packages in [`tools/installer/requirements.txt`](../../tools/installer/requirements.txt), installed into the system Python without a venv.
- The webcam must not be in use by another application.
- TX and RX laptop IP addresses must be configured; see [`docs/VLINK-TX.md`](../../docs/VLINK-TX.md).

## Steps

### Command line

Run `tx.cmd` on Windows. Do not run `tx.ps1` directly when the execution policy is Restricted.

```cmd
ffmpeg\tx\cli\tx.cmd --dest 192.168.1.102
ffmpeg\tx\cli\tx.cmd --dest 192.168.1.102 --camera 0
```

Loopback:

```cmd
ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1
```

Multiple RX units:

```cmd
ffmpeg\tx\cli\tx.cmd --dest 192.168.1.102,192.168.1.103
```

Subnet broadcast:

```cmd
ffmpeg\tx\cli\tx.cmd --broadcast --broadcast-address 192.168.1.255
ffmpeg\tx\cli\tx.cmd --broadcast
```

List cameras and print the plan without opening the camera:

```cmd
ffmpeg\tx\cli\tx.cmd --list
ffmpeg\tx\cli\tx.cmd --dry-run --dest 192.168.1.102
```

Linux (not yet tested):

```sh
./ffmpeg/tx/cli/tx.sh --dest 192.168.1.102
./ffmpeg/tx/cli/tx.sh --device /dev/video0 --dest 192.168.1.102
```

### Python

```cmd
py ffmpeg\tx\py\tx.py --dest 192.168.1.102 --camera 0
py ffmpeg\tx\py\tx.py --dest 192.168.1.102 --camera 0 --gui
py ffmpeg\tx\py\tx.py --dest 192.168.1.102,192.168.1.103
py ffmpeg\tx\py\tx.py --broadcast --broadcast-address 192.168.1.255
py ffmpeg\tx\py\tx.py --list
py ffmpeg\tx\py\tx.py --dry-run --dest 192.168.1.102
```

### Parameters

| Parameter | Default | Meaning |
|---|---|---|
| `--list` | - | List DSHOW cameras (V4L2 in `tx.sh`), then exit |
| `--camera` | `0` | Camera index or device name; `tx.sh` uses `--device` |
| `--device` | `/dev/video0` | V4L2 device for `tx.sh` |
| `--profile` | `lowlatency` | `lowlatency` (720p30 3 Mbps), `hq` (1080p30 8 Mbps), `lr` (360p30 1 Mbps) |
| `--dest` | Required unless `--broadcast` | One or more `IP[:PORT]` values; repeat the option or separate with commas |
| `--broadcast` | - | Send to the subnet broadcast address; cannot be combined with `--dest` |
| `--broadcast-address` | Automatic in PowerShell; `255.255.255.255` in sh/py | Broadcast address, for example `192.168.1.255` |
| `--adapter` | `Ethernet` | Adapter used to calculate the automatic broadcast address in PowerShell |
| `--port` | `1234` | UDP destination port |
| `--bitrate` | `0` | Bitrate in kbps; `0` follows the profile |
| `--gop` | `0` | GOP length; `0` follows fps |
| `--gui` | - | Python only: OpenCV preview; press `q` to stop |
| `--dry-run` | - | Print the plan/command without opening the camera or sending |

PowerShell uses a single hyphen (`-camera`); the `.cmd` launcher passes `--camera` through as `-camera`.

### Behavior

- Without `--dest` and without `--broadcast`, the program exits with a non-zero code.
- `--dest` and `--broadcast` cannot be combined.
- A single unicast destination uses the `mpegts` muxer to `udp://DEST:PORT?pkt_size=1316`.
- Multiple destinations use `-f tee` (PS/sh) or a local UDP relay (Python): one encode, the same stream to every destination.
- Broadcast uses a UDP URL with `broadcast=1`.
- `--bitrate` applies per stream; total unicast bitrate = bitrate x number of destinations. A warning is printed above 24 Mbps.
- The stream uses `libx264`, `yuv420p`, no audio, no B-frames, a one-second GOP, and `-map 0:v:0`.
- `tx.sh` uses V4L2 and has not yet been tested on Linux/Jetson.

## Verification

Command line:

```cmd
ffmpeg\tx\cli\tx.cmd --dry-run --dest 192.168.1.102
```

The output must contain `libx264`, `-pix_fmt yuv420p`, `-g 30`, `-bf 0`, `-map 0:v:0`, and `udp://192.168.1.102:1234?pkt_size=1316`.

Loopback: start RX with `--bind 127.0.0.1 --headless`, then run TX with `--dest 127.0.0.1` for 10 seconds. The RX log must show an fps above 0.

Python:

```cmd
py ffmpeg\tx\py\tx.py --dry-run --dest 192.168.1.102
py ffmpeg\tx\py\tx.py --list
```

With a camera, run Python TX to a headless RX; the RX status must show fps and a growing packet count. Test `--gui` briefly to confirm that the window appears and that `q` closes it cleanly.

## Troubleshooting

| Symptom | Solution |
|---|---|
| `ffmpeg is not recognized` | Install FFmpeg and reopen the terminal |
| `Device ... not found` | Run `--list` and use the exact device name |
| Script is blocked by execution policy | Run `tx.cmd`, not `tx.ps1` |
| Camera is busy | Close OBS, the browser, or another camera application |
| Video stutters | Lower the profile to `lr` or check throughput with `udp-test` |
| Total bitrate exceeds 24 Mbps | Reduce the number of destinations, the bitrate, or the profile |
| Importing `av` fails | Run `tools\installer\installer.cmd -Install` |

## Jetson note

The stock Jetson FFmpeg usually has no hardware encoder. An untested GStreamer TX example for Jetson is in [`gstreamer/README.md`](../../gstreamer/README.md).
