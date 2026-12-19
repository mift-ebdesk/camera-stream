# Dependency installer

## Purpose

Checks and installs the project dependencies on a single laptop. It does not change network settings, firewall rules, or VDLINK module configuration. The package list is kept in [`requirements.txt`](requirements.txt).

## Prerequisites

- Windows 10/11 with PowerShell 5.1, or Linux/Jetson for the `.sh` script (not yet tested).
- `winget` on Windows, used to install FFmpeg.
- Python 3.10 or newer. Python is not installed automatically by this tool.
- On Linux: `apt`, plus `ffmpeg` and `v4l-utils`, which are installed by `--install`.

## Usage

Windows, check only:

```cmd
tools\installer\installer.cmd
```

Install FFmpeg and any missing pip packages:

```cmd
tools\installer\installer.cmd -Install
```

Preview the plan without changing the system:

```cmd
tools\installer\installer.cmd -Install -WhatIf
```

Options:

| Option | Meaning |
|---|---|
| `-Install` | Install FFmpeg and run `pip install -r requirements.txt` when a package is missing or outside its range |
| `-Force` | Reinstall pip packages even when they are already inside their range |
| `-WhatIf` | Print the plan without changing the system; no administrator rights required |
| `-Help` | Show help |

Linux/Jetson (not yet tested):

```sh
./tools/installer/installer.sh
./tools/installer/installer.sh --install
./tools/installer/installer.sh --what-if
```

### requirements.txt

`requirements.txt` is the single source of package names and version ranges. It also records the exact versions that have been tested as comments. The installer reads only the package lines; the comment lines are documentation and are not enforced.

## Verification

- Check mode reports `OK`, `MISSING`, or `DIFFERENT` for Python, FFmpeg, `ffplay`, and every package in `requirements.txt`.
- `ffmpeg -version` and `ffplay -version` print version information.
- `py -c "import av, cv2, numpy; print(av.__version__)"` succeeds.
- The script exits with code 0 and reports that everything is ready when all checks pass.

## Troubleshooting

| Symptom | Solution |
|---|---|
| `winget` is not recognized | Install App Installer from the Microsoft Store or install FFmpeg manually |
| `ffmpeg` is not recognized after installation | Close and reopen the terminal so `PATH` is reloaded |
| pip refuses because of permissions | The script retries with `--user`; run it from a normal terminal without administrator rights |
| A package is reported as `DIFFERENT` | Run `installer.cmd -Install`; add `-Force` to reinstall |
| Missing `requirements.txt` | Run the installer from the complete `tools/installer` folder |
