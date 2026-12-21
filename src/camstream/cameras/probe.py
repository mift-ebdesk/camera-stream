"""Camera enumeration and capability probing.

Linux uses ``v4l2-ctl`` (v4l-utils); Windows enumeration uses ffmpeg's dshow
device list. Probing returns injectable-runner-based results so tests run
without hardware: every command accepts a ``runner`` callable
``(argv) -> (rc, stdout, stderr)``.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

Runner = Callable[[list[str]], tuple[int, str, str]]

V4L2_CTL = "v4l2-ctl"


def _real_runner(argv: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(argv, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


@dataclass
class CameraInfo:
    id: str  # stable id used in configs and port maps
    device: str  # OS-specific device identifier (path or dshow name)
    name: str
    os: str  # "linux" | "windows"


@dataclass
class Mode:
    width: int
    height: int
    fps: float  # max fps seen for this size

    @property
    def area(self) -> int:
        return self.width * self.height


def _video_devices() -> list[Path]:
    """Fallback device discovery (patchable in tests)."""
    return sorted(Path("/dev").glob("video*"))


def enumerate_cameras(runner: Runner | None = None) -> list[CameraInfo]:
    """List capture devices on this host (Linux v4l2 / Windows dshow).

    An injected ``runner`` implies a test environment: tool-availability gates
    are bypassed and the Linux path is exercised with canned responses.
    """
    if runner is None:
        runner = _real_runner
        have_v4l2_ctl = shutil.which(V4L2_CTL) is not None
    else:
        have_v4l2_ctl = True
    if have_v4l2_ctl:
        return _enumerate_linux(runner)
    if _video_devices():
        return _enumerate_linux_fallback()
    if shutil.which("ffmpeg"):
        return _enumerate_windows(runner)
    return []


def _enumerate_linux(runner: Runner) -> list[CameraInfo]:
    rc, out, _ = runner([V4L2_CTL, "--list-devices"])
    if rc != 0:
        return _enumerate_linux_fallback()
    cameras: list[CameraInfo] = []
    seen_names: set[str] = set()
    current_name: str | None = None
    for line in out.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            current_name = line.strip().rstrip(":")
            continue
        device = line.strip()
        # a camera may expose several /dev nodes (capture + metadata); the
        # first one is the capture node — keep only that
        if (
            device.startswith("/dev/video")
            and current_name
            and current_name not in seen_names
        ):
            seen_names.add(current_name)
            cameras.append(
                CameraInfo(id=current_name, device=device, name=current_name, os="linux")
            )
    return cameras


def _enumerate_linux_fallback() -> list[CameraInfo]:
    cameras: list[CameraInfo] = []
    for index, path in enumerate(_video_devices()):
        name_path = Path("/sys/class/video4linux") / path.name / "name"
        name = name_path.read_text(encoding="utf-8").strip() if name_path.is_file() else path.name
        cameras.append(CameraInfo(id=path.name, device=str(path), name=name, os="linux"))
    return cameras


def _enumerate_windows(runner: Runner) -> list[CameraInfo]:
    rc, _, err = runner(
        ["ffmpeg", "-hide_banner", "-list_devices", "-f", "dshow", "-i", "dummy"]
    )
    if rc not in (0, 1):
        return []
    text = err
    video_section = text.split("DirectShow audio devices")[0]
    if "DirectShow video devices" in video_section:
        video_section = video_section.split("DirectShow video devices", 1)[1]
    cameras: list[CameraInfo] = []
    for match in re.finditer(r'"([^"]+)"\s*=\s*"(?:[^"]*)"', video_section):
        name = match.group(1)
        cameras.append(CameraInfo(id=name, device=name, name=name, os="windows"))
    return cameras


def probe_device(device: str, runner: Runner | None = None) -> list[Mode]:
    """Probe supported capture modes (resolution + max fps).

    Full probing is implemented for Linux (``v4l2-ctl --list-formats-ext``);
    on other platforms it returns an empty list (generation then fails with
    an actionable hint).
    """
    if runner is None:
        runner = _real_runner
        if not shutil.which(V4L2_CTL):
            return []
    rc, out, _ = runner([V4L2_CTL, "-d", device, "--list-formats-ext"])
    if rc != 0:
        return []

    modes: dict[tuple[int, int], Mode] = {}
    size_re = re.compile(r"Size:\s*Discrete\s+(\d+)x(\d+)")
    interval_re = re.compile(r"Interval:\s*Discrete\s+[\d.]+s\s*\(([\d.]+)\s*fps\)")
    current: Mode | None = None
    for line in out.splitlines():
        size_match = size_re.search(line)
        if size_match:
            w, h = int(size_match.group(1)), int(size_match.group(2))
            current = modes.get((w, h)) or Mode(width=w, height=h, fps=0.0)
            modes[(w, h)] = current
            continue
        fps_match = interval_re.search(line)
        if fps_match and current is not None:
            current.fps = max(current.fps, float(fps_match.group(1)))
    return sorted(modes.values(), key=lambda m: m.area, reverse=True)
