# Camera Tool

`camera.py` detects cameras, probes supported capture modes, prints profile JSON, and generates `templates/camera/<NAME>.json` files. It requires Python 3.10 or newer. On Windows it also requires FFmpeg in `PATH` (or the WinGet FFmpeg package).

On Linux, `v4l2-ctl` is recommended for device names and mode probing. Without it, the tool falls back to `/dev/v4l/by-id` or `/dev/video*` nodes and recommends default modes.

## Usage

```sh
./tools/camera/camera.sh
```

```cmd
tools\camera\camera.cmd
```

With a terminal, the default interactive mode lists cameras, probes the selected camera, and lets you print the profile JSON or generate a file. Without a terminal, use an explicit action:

| Option | Meaning |
|---|---|
| `--list` | List detected cameras and existing camera profiles |
| `--probe INDEX` | List supported capture modes for one camera |
| `--print INDEX` | Print generated profile JSON for one camera to stdout |
| `--generate NAME [INDEX]` | Write `templates/camera/NAME.json` (default camera `INDEX` is `0`) |
| `--device-index INDEX` | Print the device name/string for one camera and exit |
| `--width N`, `--height N` | Custom profile capture size for `--print`/`--generate` (must be used together) |
| `--fps N` | Custom profile FPS for `--print`/`--generate` |
| `--bitrate N` | Custom profile bitrate in kbps for `--print`/`--generate` |
| `--force` | Overwrite an existing profile file in `--generate` mode |

`--print` writes only JSON to stdout; warnings and errors go to stderr.

## Generated profiles

- `lr`: prefers 640x480 capture; output 640x360 (clamped to the capture size when needed), 1 Mbps.
- `hd`: prefers 1280x720 capture; output 1280x720 (clamped to the capture size when needed), 3 Mbps.
- `max`: highest supported resolution, then highest FPS at that resolution; estimated bitrate with a warning above 24 Mbps.
- `custom`: seeded from the `max` mode or built from `--width`/`--height`/`--fps`/`--bitrate`; requested sizes and FPS are matched to the nearest supported mode.

When the requested target is unavailable, the tool picks the nearest supported mode without upscaling and prints a warning. If probing finds no modes, it uses 1280x720@30 defaults and warns.

`--generate` writes atomically, refuses to overwrite without `--force`, and keeps an existing device entry for the other OS when overwriting a profile.
