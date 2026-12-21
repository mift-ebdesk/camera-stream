# Camera Profiles

Each camera is described by one committed JSON file at `templates/camera/<NAME>.json`, for example `templates/camera/CAMERA-1.json` or `templates/camera/CAMERA-JETSON.json`. Use letters, digits, `_` and `-` for camera and profile names.

The loader only reads top-level `templates/camera/*.json` files. Files inside subdirectories such as `examples/` are for reference and are not loaded.

## Schema

```json
{
  "schema_version": 1,
  "device": {
    "windows": "USB Camera",
    "linux": "/dev/v4l/by-id/usb-example-video-index0"
  },
  "default_profile": "hd",
  "profiles": {
    "lr": {
      "capture": {
        "width": 640,
        "height": 480,
        "fallbacks": [
          {"width": 640, "height": 360}
        ]
      },
      "output": {"width": 640, "height": 360},
      "fps": 30,
      "bitrate_kbps": 1000
    },
    "hd": {
      "capture": {"width": 1280, "height": 720},
      "output": {"width": 1280, "height": 720},
      "fps": 30,
      "bitrate_kbps": 3000
    },
    "max": {
      "capture": {"width": 1920, "height": 1080},
      "output": {"width": 1920, "height": 1080},
      "fps": 30,
      "bitrate_kbps": 8000
    },
    "custom": {
      "capture": {"width": 1280, "height": 720},
      "output": {"width": 1280, "height": 720},
      "fps": 30,
      "bitrate_kbps": 3000
    }
  }
}
```

Field rules:

- `schema_version` must be `1`.
- `device` must define at least one of `windows` (DSHOW device name) or `linux` (V4L2 device path). A non-empty string is required for each entry present.
- `default_profile` must name one of the profiles in `profiles`.
- `profiles` must not be empty and may contain standard names (`lr`, `hd`, `max`, `custom`) plus additional names such as `night`.
- Each profile requires `capture.width`, `capture.height`, `output.width`, `output.height`, `fps` and `bitrate_kbps`. All are positive integers.
- `capture.fallbacks` is optional; each fallback is an object with positive integer `width` and `height`. Keep capture sizes at least as large as the output size to avoid upscaling. `tx.py` tries these fallback sizes in order when the primary capture mode cannot be opened; `tx.sh` and `tx.ps1` currently use the primary capture size only.
- `gop` is optional and defaults to `fps` when omitted, keeping a one-second keyframe interval.

## Standard profiles

| Profile | Purpose | Target |
|---|---|---|
| `lr` | Low bitrate | 640x360@30, 1 Mbps, capture 640x480 |
| `hd` | Default balanced profile | 1280x720@30, 3 Mbps |
| `max` | Highest quality supported by the camera | Highest resolution, then highest FPS at that resolution; estimated bitrate |
| `custom` | User-editable starter profile | Generated from the selected or recommended capture mode |

`tx.py`, `tx.ps1` and `tx.sh` have a built-in fallback (`lr` and `hd`, default `hd`) when `--camera` is not a camera JSON. `max` and `custom` require a camera profile JSON.

The `max` profile bitrate is estimated from resolution and FPS. If the estimate exceeds 24 Mbps (the contract limit for a single stream), the generator warns about possible packet loss on constrained links.

## Generating a profile

Run the camera tool to detect cameras, probe supported modes, and write a profile:

```sh
./tools/camera/camera.sh
```

```cmd
tools\camera\camera.cmd
```

Non-interactive examples:

```sh
./tools/camera/camera.sh --list
./tools/camera/camera.sh --probe 0
./tools/camera/camera.sh --print 0 > templates/camera/CAMERA-1.json
./tools/camera/camera.sh --generate CAMERA-1 0
./tools/camera/camera.sh --generate CAMERA-1 0 --force
```

On Windows use `tools\camera\camera.cmd` with the same options.

Generation rules:

- The tool detects DSHOW cameras on Windows and V4L2 devices on Linux.
- It never upscales. If an exact target mode is unavailable, it uses the nearest supported mode and prints a warning.
- `max` selects the highest supported resolution, then the highest FPS at that resolution.
- If probing finds no modes, the tool falls back to 1280x720@30 and prints a warning.
- `--print` writes pure JSON to stdout; warnings go to stderr.
- `--generate NAME [INDEX]` writes `templates/camera/NAME.json` atomically, refuses to overwrite unless `--force` is supplied, and preserves an existing device entry for the other OS when overwriting.
- Use `--width`, `--height`, `--fps` and `--bitrate` to seed the `custom` profile. `--width` and `--height` must be used together.
- Run `tools/camera/camera.sh --list` (or `camera.cmd --list`) to check which JSON device entries match detected cameras on the current OS.
