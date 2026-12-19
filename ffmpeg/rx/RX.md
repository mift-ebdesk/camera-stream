# RX FFmpeg

The RX side receives MPEG-TS over UDP from TX or relay, decodes H.264, displays the video, and optionally records it without re-encoding.

## Purpose

Provide two ways to receive the stream:

| Method | Location | Tools |
|---|---|---|
| Command line | `cli/rx.cmd`, `cli/rx.ps1`, `cli/rx.sh` | `ffplay` and `ffmpeg` |
| Python program | `py/rx.py` | PyAV and OpenCV |

Both methods follow [`docs/STREAM-CONTRACT.md`](../../docs/STREAM-CONTRACT.md) and can receive from a TX using either method.

## Prerequisites

- Windows: FFmpeg (including `ffplay`) on `PATH`, usually installed with `winget install Gyan.FFmpeg`.
- Python: Python 3.10+ and the packages in [`tools/installer/requirements.txt`](../../tools/installer/requirements.txt).
- RX firewall allows UDP 1234; the quick option is `tools\setup\setup-ip.cmd --firewall` (administrator rights required).
- TX is running or ready to start.

## Steps

### Command line

```cmd
ffmpeg\rx\cli\rx.cmd
ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1
ffmpeg\rx\cli\rx.cmd --record recording.mp4
ffmpeg\rx\cli\rx.cmd --headless
ffmpeg\rx\cli\rx.cmd --record test.mp4 --headless
ffmpeg\rx\cli\rx.cmd --record .\test.mp4
ffmpeg\rx\cli\rx.cmd --record out\test.mp4
ffmpeg\rx\cli\rx.cmd --fullscreen
```

Linux (not yet tested):

```sh
./ffmpeg/rx/cli/rx.sh --bind 0.0.0.0 --port 1234
```

### Python

```cmd
py ffmpeg\rx\py\rx.py
py ffmpeg\rx\py\rx.py --bind 127.0.0.1
py ffmpeg\rx\py\rx.py --record recording.mp4
py ffmpeg\rx\py\rx.py --headless
```

### Parameters

| Parameter | Default | Meaning |
|---|---|---|
| `--bind` | `0.0.0.0` | Local address to listen on; `127.0.0.1` for loopback; `0.0.0.0` is required for broadcast |
| `--port` | `1234` | UDP port |
| `--record` | - | Save MP4 without re-encoding; a filename only goes to `ffmpeg/rx/record/`, while an explicit path is used as given |
| `--fullscreen` | - | Full-screen video window |
| `--headless` | - | No window; print status to the terminal |
| `--probesize` | `32` | Small initial probe for faster display |
| `--analyzeduration` | `0` | Zero initial analysis for faster display |

### Command-line modes

| Combination | Result |
|---|---|
| No options | `ffplay` displays the video directly |
| `--record file.mp4` | `ffmpeg` copies to the file while forwarding to `127.0.0.1:<port+1>`; `ffplay` displays the relay |
| `--headless` | `ffmpeg -f null -` prints fps and packet count |
| `--headless --record file.mp4` | Copy to file only, with no window |
| `--fullscreen` | Display mode with a full-screen window |

### Recording

- Recording happens only on RX and uses stream copy.
- If `--record` receives only a filename (no folder), the file is stored in `ffmpeg/rx/record/` relative to the module root, not the working directory.
- A path containing a folder, an absolute path, or a leading `~` is treated as explicit and used as given. Examples: `./test.mp4`, `out/test.mp4`, `D:\video\test.mp4`.
- The default directory can be redirected with `CAMERA_STREAMER_RECORD_DIR`. A relative value is resolved from the module root. Examples: `set CAMERA_STREAMER_RECORD_DIR=D:\video` on Windows or `export CAMERA_STREAMER_RECORD_DIR=~/video` on Linux before starting RX.
- The contents of `ffmpeg/rx/record/` are ignored by Git.

### Python behavior

- Demux MPEG-TS from UDP, decode H.264, and display it through OpenCV with fps and kbps overlays.
- Without a window, status is printed once per second.
- `--record` copies packets to MP4 without re-encoding, together with display or headless mode.
- `q` or ESC closes the window; Ctrl+C stops cleanly and finalizes the recording.

## Verification

Headless loopback:

```cmd
ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1 --headless
ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1
```

RX status must show fps close to 30 and a continuously increasing packet count. Stop TX; RX stays alive until stopped manually.

Record for 10 seconds, then stop with Ctrl+C:

```cmd
ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1 --headless --record test.mp4
ffprobe -v error -show_entries stream=codec_name,width,height -show_entries format=duration -of default=nw=1 ffmpeg\rx\record\test.mp4
```

The result must be `h264` at the TX profile resolution and with a duration matching the stream.

Python: run `py ffmpeg\rx\py\rx.py --bind 127.0.0.1 --headless` together with TX and confirm that fps is above zero; repeat with `--record test.mp4` and inspect the file.

## Troubleshooting

| Symptom | Solution |
|---|---|
| No window or status | Make sure TX is running, `--bind` is correct, and the firewall allows UDP 1234 |
| `Address already in use` | The port is used by another process; stop it or change `--port` |
| Video stays black | Use the defaults `--probesize 32 --analyzeduration 0`; make sure TX sends a keyframe every second |
| Window cannot be closed | Press `q`, ESC, or Ctrl+C in the terminal |
| MP4 is corrupt after a forced stop | Stop with Ctrl+C; do not force-kill the process |
| Broadcast is not received | Use `--bind 0.0.0.0` |
| Importing `av`/`cv2` fails | Run `tools\installer\installer.cmd -Install` |
