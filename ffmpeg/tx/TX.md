# TX FFmpeg

The TX side captures video from a webcam, encodes it as H.264, and sends MPEG-TS over UDP to the RX laptop or relay through the VDLINK module.

## Purpose

Provide two ways to send the same stream:

| Method | Location | Tools |
|---|---|---|
| Command line | `cli/tx.cmd`, `cli/tx.ps1`, `cli/tx.sh` | FFmpeg through a wrapper script |
| Python program | `py/tx.py` | PyAV and OpenCV, with optional `--gui` |

Both methods follow [`docs/CONTRACT.md`](../../docs/CONTRACT.md). An RX using either method can receive the stream.

## Prerequisites

- Windows uses PowerShell 5.1 or newer; FFmpeg must be on `PATH` (`winget install Gyan.FFmpeg`).
- For Python: Python 3.10+ and the packages in [`tools/installer/requirements.txt`](../../tools/installer/requirements.txt), installed into the system Python without a venv.
- The webcam must not be in use by another application.
- Create `templates/credential/ips.env` from [`templates/credential/ips.example.env`](../../templates/credential/ips.example.env) with your host IP addresses; see [`docs/VDLINK.md`](../../docs/VDLINK.md). A literal IP can still be passed on the command line.
- TX and RX host IP addresses must be configured; see [`docs/VDLINK.md`](../../docs/VDLINK.md).
- Camera profiles are stored in `templates/camera/<NAME>.json`; see [`templates/camera/README.md`](../../templates/camera/README.md). Use [`tools/camera/README.md`](../../tools/camera/README.md) to detect cameras, probe modes, and generate profiles. Without a camera JSON, `lr` and `hd` remain available as built-in profiles.

## Steps

### Command line

Run `tx.cmd` on Windows. Do not run `tx.ps1` directly when the execution policy is Restricted.

```cmd
ffmpeg\tx\cli\tx.cmd --dest RX_HOST
ffmpeg\tx\cli\tx.cmd --dest RX_HOST --camera 0
ffmpeg\tx\cli\tx.cmd --dest RX_HOST --camera CAMERA-1
ffmpeg\tx\cli\tx.cmd --dest RX_HOST --camera CAMERA-1 --profile max
```

Loopback:

```cmd
ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1
```

Multiple RX units:

```cmd
ffmpeg\tx\cli\tx.cmd --dest RX_HOST,RELAY_HOST
```

Subnet broadcast:

```cmd
ffmpeg\tx\cli\tx.cmd --broadcast --broadcast-address BROADCAST_ADDRESS
ffmpeg\tx\cli\tx.cmd --broadcast
```

List cameras and existing profiles, and print the plan without opening the camera:

```cmd
tools\camera\camera.cmd --list
ffmpeg\tx\cli\tx.cmd --dry-run --dest RX_HOST
```

Linux (not yet tested):

```sh
./ffmpeg/tx/cli/tx.sh --dest RX_HOST
./ffmpeg/tx/cli/tx.sh --device /dev/video0 --dest RX_HOST
./ffmpeg/tx/cli/tx.sh --camera CAMERA-1 --dest RX_HOST
```

### Python

```cmd
py ffmpeg\tx\py\tx.py --dest RX_HOST --camera 0
py ffmpeg\tx\py\tx.py --dest RX_HOST --camera CAMERA-1
py ffmpeg\tx\py\tx.py --dest RX_HOST --camera 0 --gui
py ffmpeg\tx\py\tx.py --dest RX_HOST,RELAY_HOST
py ffmpeg\tx\py\tx.py --broadcast --broadcast-address BROADCAST_ADDRESS
py ffmpeg\tx\py\tx.py --dry-run --dest RX_HOST
```

### Parameters

| Parameter | Default | Meaning |
|---|---|---|
| `--camera` | `0` | Camera profile name from `templates/camera/`, numeric device index, or literal device name/path; `tx.sh` also keeps `--device` |
| `--device` | `/dev/video0` | V4L2 device for `tx.sh`; cannot be combined with `--camera` |
| `--profile` | JSON `default_profile`, or `hd` for built-in profiles | Profile name such as `lr`, `hd`, `max`, `custom`, or an extra camera-specific profile; `max` and `custom` require a camera JSON |
| `--dest` | `RX_HOST` from credentials when omitted; required unless `--broadcast` | One or more `IP[:PORT]` or credential keys; repeat the option or separate with commas |
| `--broadcast` | - | Send to the subnet broadcast address; cannot be combined with `--dest` |
| `--broadcast-address` | `BROADCAST_ADDRESS` from credentials; automatic in PowerShell or `255.255.255.255` in sh/py as fallback | Broadcast address as a credential key or literal IP |
| `--adapter` | `Ethernet` | Adapter used to calculate the automatic broadcast address in PowerShell |
| `--port` | `1234` | UDP destination port |
| `--bitrate` | `0` | Bitrate in kbps; `0` follows the profile |
| `--gop` | `0` | GOP length; `0` follows fps |
| `--gui` | - | Python only: OpenCV preview; press `q` to stop |
| `--dry-run` | - | Print the plan/command without opening the camera or sending |

PowerShell uses a single hyphen (`-camera`); the `.cmd` launcher passes `--camera` through as `-camera`.

### Behavior

- Without `--dest` and without `--broadcast`, the program uses `RX_HOST` from `templates/credential/ips.env`; if that key is not defined, it exits with a non-zero code.
- IP arguments accept credential keys such as `RX_HOST` or `BROADCAST_ADDRESS`; a literal IP overrides the file.
- `--dest` and `--broadcast` cannot be combined.
- A single unicast destination uses the `mpegts` muxer to `udp://DEST:PORT?pkt_size=1316`.
- Multiple destinations use `-f tee` (PS/sh) or a local UDP relay (Python): one encode, the same stream to every destination.
- Broadcast uses a UDP URL with `broadcast=1`.
- `--bitrate` applies per stream; total unicast bitrate = bitrate x number of destinations. A warning is printed above 24 Mbps.
- Profiles define capture size, output size, FPS, bitrate, and optional GOP. Encoded FPS and default GOP follow the profile.
- When `--camera` names a camera JSON, its device entry for the current OS and its profiles are used. Otherwise `--camera` is resolved as a numeric device index, then as a literal device name/path.
- `tx.py` tries `capture.fallbacks` from the selected camera profile when the primary capture mode cannot be opened; `tx.sh` and `tx.ps1` use the primary capture size only.
- The stream uses `libx264`, `yuv420p`, no audio, no B-frames, keyframes every second (`gop` defaults to `fps`), and `-map 0:v:0`.
- `tx.sh` uses V4L2 and has not yet been tested on Linux/Jetson.

## Verification

Command line:

```cmd
ffmpeg\tx\cli\tx.cmd --dry-run --dest RX_HOST
```

The output must contain `libx264`, `-pix_fmt yuv420p`, `-g 30`, `-bf 0`, `-map 0:v:0`, and `udp://<RX_HOST>:1234?pkt_size=1316`.

Loopback: start RX with `--bind 127.0.0.1 --headless`, then run TX with `--dest 127.0.0.1` for 10 seconds. The RX log must show an fps above 0.

Python:

```cmd
py ffmpeg\tx\py\tx.py --dry-run --dest RX_HOST
```

Camera profiles:

```cmd
tools\camera\camera.cmd --list
tools\camera\camera.cmd --probe 0
tools\camera\camera.cmd --generate CAMERA-1 0
ffmpeg\tx\cli\tx.cmd --dry-run --dest RX_HOST --camera CAMERA-1 --profile max
```

With a camera, run Python TX to a headless RX; the RX status must show fps and a growing packet count. Test `--gui` briefly to confirm that the window appears and that `q` closes it cleanly.

## Troubleshooting

| Symptom | Solution |
|---|---|
| `ffmpeg is not recognized` | Install FFmpeg and reopen the terminal |
| `Device ... not found` | Run `tools\camera\camera.cmd --list` and use the exact device name, or generate a camera profile |
| Script is blocked by execution policy | Run `tx.cmd`, not `tx.ps1` |
| Camera is busy | Close OBS, the browser, or another camera application |
| Video stutters | Lower the profile to `lr` or check throughput with `udp-test` |
| Total bitrate exceeds 24 Mbps | Reduce the number of destinations, the bitrate, or the profile |
| Importing `av` fails | Run `tools\installer\installer.cmd -Install` |

## Jetson note

The stock Jetson FFmpeg usually has no hardware encoder. An untested GStreamer TX example for Jetson is in [`gstreamer/README.md`](../../gstreamer/README.md).
