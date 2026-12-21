#!/usr/bin/env python3
"""Detect cameras, probe capture modes, and generate camera profile JSON."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def _load_config():
    candidate = Path(__file__).resolve().parents[1] / "config" / "load.py"
    if not candidate.is_file():
        raise RuntimeError("tools/config/load.py was not found.")
    spec = importlib.util.spec_from_file_location("config_load", candidate)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


config = _load_config()


class CameraToolError(Exception):
    """A camera detection, probing, or generation error."""


@dataclass(frozen=True)
class CaptureMode:
    width: int
    height: int
    fps: int

    @property
    def pixels(self) -> int:
        return self.width * self.height

    def label(self) -> str:
        return f"{self.width}x{self.height}@{self.fps}"


@dataclass
class Device:
    index: int
    name: str
    device: str
    platform: str
    modes: list[CaptureMode] | None = field(default=None)


DSHOW_RANGE = re.compile(
    r"min\s+s=(\d+)x(\d+)\s+fps=([0-9.]+)\s+"
    r"max\s+s=(\d+)x(\d+)\s+fps=([0-9.]+)",
    re.IGNORECASE,
)
V4L2_SIZE_DISCRETE = re.compile(r"Size:\s+Discrete\s+(\d+)x(\d+)")
V4L2_SIZE_STEPWISE = re.compile(
    r"Size:\s+Stepwise\s+(\d+)x(\d+)\s*-\s*(\d+)x(\d+)"
)
V4L2_FPS = re.compile(r"([0-9.]+)\s+fps\b")
STANDARD_SIZES = (
    (640, 360),
    (640, 480),
    (1280, 720),
    (1920, 1080),
    (3840, 2160),
)


def find_ffmpeg() -> str:
    command = shutil.which("ffmpeg")
    if command:
        return command
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        package_root = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
        if package_root.is_dir():
            for candidate in package_root.rglob("ffmpeg.exe"):
                if "Gyan.FFmpeg" in str(candidate):
                    return str(candidate)
    raise CameraToolError(
        "FFmpeg was not found in PATH or the WinGet package directory."
    )


def run_command(command: list[str], timeout: int = 10) -> tuple[int, str, str]:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise CameraToolError(f"'{command[0]}' was not found.") from exc
    except subprocess.TimeoutExpired as exc:
        raise CameraToolError(
            f"Command timed out after {timeout}s: {' '.join(command)}"
        ) from exc
    return result.returncode, result.stdout, result.stderr


def parse_dshow_devices(output: str) -> list[str]:
    return re.findall(r'"([^"]+)"\s+\(video\)', output)


def _fps_value(value: str) -> int:
    return max(1, int(round(float(value))))


def parse_dshow_modes(output: str) -> list[CaptureMode]:
    ranges: list[tuple[int, int, int, int, int, int]] = []
    for match in DSHOW_RANGE.finditer(output):
        min_w, min_h, min_fps, max_w, max_h, max_fps = match.groups()
        values = (
            int(min_w),
            int(min_h),
            _fps_value(min_fps),
            int(max_w),
            int(max_h),
            _fps_value(max_fps),
        )
        if values[0] > 0 and values[1] > 0 and values[3] > 0 and values[4] > 0:
            ranges.append(values)

    modes: set[CaptureMode] = set()
    for min_w, min_h, min_fps, max_w, max_h, max_fps in ranges:
        modes.add(CaptureMode(max_w, max_h, max_fps))
        modes.add(CaptureMode(min_w, min_h, min_fps))
        for width, height in STANDARD_SIZES:
            if min_w <= width <= max_w and min_h <= height <= max_h and min_fps <= 30 <= max_fps:
                modes.add(CaptureMode(width, height, 30))
    return sorted(modes, key=lambda mode: (-mode.pixels, -mode.fps, mode.width))


def probe_windows_modes(ffmpeg: str, device_name: str) -> list[CaptureMode]:
    command = [
        ffmpeg,
        "-hide_banner",
        "-f",
        "dshow",
        "-list_options",
        "true",
        "-i",
        f"video={device_name}",
    ]
    _returncode, stdout, stderr = run_command(command, timeout=10)
    return parse_dshow_modes(stdout + "\n" + stderr)


def parse_v4l2_devices(output: str) -> list[tuple[str, list[str]]]:
    groups: list[tuple[str, list[str]]] = []
    current_name = ""
    current_nodes: list[str] = []

    def flush() -> None:
        nonlocal current_name, current_nodes
        if current_name and current_nodes:
            groups.append((current_name, current_nodes))
        current_name = ""
        current_nodes = []

    for raw_line in output.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("/dev/video"):
            current_nodes.append(stripped)
        elif not raw_line.startswith((" ", "\t")) and line.endswith(":"):
            flush()
            current_name = line[:-1].strip()
    flush()
    return groups


def parse_v4l2_formats(output: str) -> list[CaptureMode]:
    modes: set[CaptureMode] = set()
    current_sizes: list[tuple[int, int]] = []
    for line in output.splitlines():
        discrete = V4L2_SIZE_DISCRETE.search(line)
        if discrete:
            width, height = int(discrete.group(1)), int(discrete.group(2))
            current_sizes = [(width, height)] if width > 0 and height > 0 else []
            continue
        stepwise = V4L2_SIZE_STEPWISE.search(line)
        if stepwise:
            min_w, min_h = int(stepwise.group(1)), int(stepwise.group(2))
            max_w, max_h = int(stepwise.group(3)), int(stepwise.group(4))
            sizes = {(min_w, min_h), (max_w, max_h)}
            for width, height in STANDARD_SIZES:
                if min_w <= width <= max_w and min_h <= height <= max_h:
                    sizes.add((width, height))
            current_sizes = sorted(
                (width, height)
                for width, height in sizes
                if width > 0 and height > 0
            )
            continue
        if "Interval:" in line and current_sizes:
            for fps_text in V4L2_FPS.findall(line):
                fps = _fps_value(fps_text)
                for width, height in current_sizes:
                    modes.add(CaptureMode(width, height, fps))
    return sorted(modes, key=lambda mode: (-mode.pixels, -mode.fps, mode.width))


def prefer_v4l2_by_id(node: str) -> str:
    target = Path(node).resolve()
    for base in (Path("/dev/v4l/by-id"), Path("/dev/v4l/by-path")):
        if not base.is_dir():
            continue
        for candidate in sorted(base.iterdir()):
            try:
                if candidate.resolve() == target:
                    return str(candidate)
            except OSError:
                continue
    return node


def probe_linux_modes(node: str, v4l2_ctl: str | None = None) -> list[CaptureMode]:
    tool = v4l2_ctl or shutil.which("v4l2-ctl")
    if not tool:
        return []
    command = [tool, "-d", node, "--list-formats-ext"]
    _returncode, stdout, stderr = run_command(command, timeout=10)
    return parse_v4l2_formats(stdout + "\n" + stderr)


def detect_windows_devices() -> list[Device]:
    ffmpeg = find_ffmpeg()
    command = [
        ffmpeg,
        "-hide_banner",
        "-list_devices",
        "true",
        "-f",
        "dshow",
        "-i",
        "dummy",
    ]
    _returncode, stdout, stderr = run_command(command, timeout=10)
    names = parse_dshow_devices(stdout + "\n" + stderr)
    return [
        Device(index=index, name=name, device=name, platform="windows")
        for index, name in enumerate(names)
    ]


def _fallback_linux_devices() -> list[Device]:
    paths: list[Path] = []
    by_id = Path("/dev/v4l/by-id")
    if by_id.is_dir():
        grouped: dict[str, Path] = {}
        for candidate in sorted(by_id.iterdir()):
            key = re.sub(r"-video-index\d+$", "", candidate.name)
            if key not in grouped or candidate.name.endswith("-video-index0"):
                grouped[key] = candidate
        paths.extend(grouped[key] for key in sorted(grouped))
    if not paths:
        paths.extend(sorted(Path("/dev").glob("video*")))
    return [
        Device(index=index, name=path.name, device=str(path), platform="linux")
        for index, path in enumerate(paths)
    ]


def detect_linux_devices() -> list[Device]:
    v4l2_ctl = shutil.which("v4l2-ctl")
    if not v4l2_ctl:
        return _fallback_linux_devices()
    try:
        _returncode, stdout, stderr = run_command(
            [v4l2_ctl, "--list-devices"], timeout=10
        )
    except CameraToolError:
        return _fallback_linux_devices()
    groups = parse_v4l2_devices(stdout + "\n" + stderr)
    if not groups:
        return _fallback_linux_devices()

    devices: list[Device] = []
    for name, nodes in groups:
        selected_node = ""
        selected_modes: list[CaptureMode] = []
        for node in nodes:
            modes = probe_linux_modes(node, v4l2_ctl)
            if modes:
                selected_node = node
                selected_modes = modes
                break
        if not selected_node:
            selected_node = nodes[0]
        devices.append(
            Device(
                index=len(devices),
                name=name,
                device=prefer_v4l2_by_id(selected_node),
                platform="linux",
                modes=selected_modes,
            )
        )
    return devices


def detect_devices(platform: str | None = None) -> list[Device]:
    platform = platform or config.current_platform()
    if platform == "windows":
        return detect_windows_devices()
    if platform == "linux":
        return detect_linux_devices()
    raise CameraToolError(f"Unsupported platform '{platform}'.")


def ensure_modes(device: Device) -> list[CaptureMode]:
    if device.modes is None:
        if device.platform == "windows":
            device.modes = probe_windows_modes(find_ffmpeg(), device.device)
        else:
            device.modes = probe_linux_modes(device.device)
    return device.modes


def format_modes(modes: list[CaptureMode], limit: int = 8) -> str:
    if not modes:
        return "not detected"
    labels = [mode.label() for mode in modes[:limit]]
    if len(modes) > limit:
        labels.append(f"... (+{len(modes) - limit} more)")
    return ", ".join(labels)


def select_size(
    sizes: set[tuple[int, int]],
    target: tuple[int, int],
    minimum: tuple[int, int] | None = None,
) -> tuple[int, int]:
    if target in sizes:
        return target
    candidates = list(sizes)
    if minimum is not None:
        satisfactory = [
            size for size in candidates if size[0] >= minimum[0] and size[1] >= minimum[1]
        ]
        if satisfactory:
            candidates = satisfactory
    if any(
        size[0] >= (minimum or target)[0] and size[1] >= (minimum or target)[1]
        for size in candidates
    ):
        # Keep the capture close to the target while avoiding unnecessary overshoot.
        return min(
            candidates,
            key=lambda size: (
                abs(size[0] - target[0]) + abs(size[1] - target[1]),
                size[0] * size[1],
            ),
        )
    return max(candidates, key=lambda size: (size[0] * size[1], size[0]))


def choose_tier_mode(
    modes: list[CaptureMode],
    capture_width: int,
    capture_height: int,
    output_width: int,
    output_height: int,
    target_fps: int = 30,
) -> tuple[CaptureMode, int, int]:
    if not modes:
        return (
            CaptureMode(capture_width, capture_height, target_fps),
            output_width,
            output_height,
        )

    sizes = {(mode.width, mode.height) for mode in modes}
    selected_width, selected_height = select_size(
        sizes,
        (capture_width, capture_height),
        minimum=(output_width, output_height),
    )
    matching = [
        mode
        for mode in modes
        if (mode.width, mode.height) == (selected_width, selected_height)
    ]
    selected = min(
        matching, key=lambda mode: (abs(mode.fps - target_fps), -mode.fps)
    )
    return (
        selected,
        min(output_width, selected.width),
        min(output_height, selected.height),
    )


def choose_custom_mode(
    modes: list[CaptureMode],
    width: int | None,
    height: int | None,
    fps: int | None,
) -> CaptureMode:
    if not modes:
        return CaptureMode(
            int(width or 1280), int(height or 720), int(fps or 30)
        )
    sizes = {(mode.width, mode.height) for mode in modes}
    if width is not None and height is not None:
        selected_width, selected_height = select_size(sizes, (int(width), int(height)))
    else:
        best = choose_max_mode(modes)
        selected_width, selected_height = best.width, best.height
    matching = [
        mode
        for mode in modes
        if (mode.width, mode.height) == (selected_width, selected_height)
    ]
    if fps is not None:
        selected = min(
            matching, key=lambda mode: (abs(mode.fps - int(fps)), -mode.fps)
        )
    else:
        selected = max(matching, key=lambda mode: mode.fps)
    return selected


def choose_max_mode(modes: list[CaptureMode]) -> CaptureMode:
    if not modes:
        return CaptureMode(1280, 720, 30)
    best_size = max(
        ((mode.width, mode.height) for mode in modes),
        key=lambda size: (size[0] * size[1], size[0], size[1]),
    )
    fps = max(
        mode.fps
        for mode in modes
        if (mode.width, mode.height) == best_size
    )
    return CaptureMode(best_size[0], best_size[1], fps)


def estimate_bitrate_kbps(width: int, height: int, fps: int) -> int:
    estimate = width * height * fps * 0.12 / 1000.0
    rounded = int(round(estimate / 500.0) * 500)
    return max(500, rounded)


def fallback_sizes(
    modes: list[CaptureMode],
    primary: CaptureMode,
    fps: int,
    min_width: int = 1,
    min_height: int = 1,
    limit: int = 2,
) -> list[tuple[int, int]]:
    resolutions: dict[tuple[int, int], int] = {}
    for mode in modes:
        size = (mode.width, mode.height)
        if size == (primary.width, primary.height):
            continue
        if mode.width * mode.height >= primary.pixels:
            continue
        if mode.width < min_width or mode.height < min_height:
            continue
        resolutions[size] = max(resolutions.get(size, 0), mode.fps)
    candidates = [
        size for size, max_fps in resolutions.items() if max_fps >= fps
    ]
    candidates.sort(key=lambda size: (-(size[0] * size[1]), size[0]))
    return candidates[:limit]


def profile_entry(
    capture: CaptureMode,
    output_width: int,
    output_height: int,
    bitrate_kbps: int,
    fallbacks: list[tuple[int, int]] | None = None,
) -> dict[str, Any]:
    capture_data: dict[str, Any] = {
        "width": capture.width,
        "height": capture.height,
    }
    if fallbacks:
        capture_data["fallbacks"] = [
            {"width": width, "height": height} for width, height in fallbacks
        ]
    return {
        "capture": capture_data,
        "output": {"width": output_width, "height": output_height},
        "fps": capture.fps,
        "bitrate_kbps": bitrate_kbps,
        "gop": capture.fps,
    }


def build_camera_data(
    device: Device,
    custom_width: int | None = None,
    custom_height: int | None = None,
    custom_fps: int | None = None,
    custom_bitrate: int | None = None,
) -> tuple[dict[str, Any], list[str]]:
    modes = ensure_modes(device)
    warnings: list[str] = []
    if not modes:
        warnings.append(
            "No capture modes were detected; using 1280x720@30 defaults. "
            "Edit the generated JSON after checking the camera."
        )

    lr_capture, lr_width, lr_height = choose_tier_mode(
        modes, 640, 480, 640, 360, 30
    )
    hd_capture, hd_width, hd_height = choose_tier_mode(
        modes, 1280, 720, 1280, 720, 30
    )
    max_mode = choose_max_mode(modes)

    for label, mode, output_size, capture_size in (
        ("lr", lr_capture, (lr_width, lr_height), (640, 480)),
        ("hd", hd_capture, (hd_width, hd_height), (1280, 720)),
    ):
        if not modes:
            break
        if (mode.width, mode.height) != capture_size:
            detail = (
                f"using {mode.width}x{mode.height}@{mode.fps} without upscaling"
            )
            warnings.append(
                f"{label} target capture {capture_size[0]}x{capture_size[1]} is "
                f"not supported; {detail}."
            )
        if mode.fps != 30:
            warnings.append(
                f"{label} target 30 FPS is not supported at "
                f"{mode.width}x{mode.height}; using {mode.fps} FPS."
            )
        target_output = (640, 360) if label == "lr" else (1280, 720)
        if output_size != target_output:
            warnings.append(
                f"{label} output was clamped to {output_size[0]}x{output_size[1]} "
                f"to avoid upscaling from {mode.width}x{mode.height}."
            )

    lr_fallbacks = fallback_sizes(
        modes, lr_capture, lr_capture.fps, lr_width, lr_height
    )
    hd_fallbacks = fallback_sizes(
        modes, hd_capture, hd_capture.fps, hd_width, hd_height
    )

    custom_capture = choose_custom_mode(
        modes, custom_width, custom_height, custom_fps
    )
    if modes and custom_width is not None and custom_height is not None:
        if (custom_capture.width, custom_capture.height) != (
            custom_width,
            custom_height,
        ):
            warnings.append(
                f"custom target capture {custom_width}x{custom_height} is not "
                f"supported; using {custom_capture.width}x{custom_capture.height}."
            )
    if modes and custom_fps is not None and custom_capture.fps != custom_fps:
        warnings.append(
            f"custom target {custom_fps} FPS is not supported at "
            f"{custom_capture.width}x{custom_capture.height}; "
            f"using {custom_capture.fps} FPS."
        )
    custom_bitrate_kbps = (
        int(custom_bitrate)
        if custom_bitrate is not None
        else estimate_bitrate_kbps(
            custom_capture.width, custom_capture.height, custom_capture.fps
        )
    )

    max_bitrate = estimate_bitrate_kbps(max_mode.width, max_mode.height, max_mode.fps)
    if max_bitrate > 24000:
        warnings.append(
            f"max profile bitrate estimate is {max_bitrate} kbps, above the "
            "24 Mbps contract limit; expect packet loss on constrained links."
        )

    data = {
        "schema_version": 1,
        "device": {device.platform: device.device},
        "default_profile": "hd",
        "profiles": {
            "lr": profile_entry(
                lr_capture, lr_width, lr_height, 1000, lr_fallbacks
            ),
            "hd": profile_entry(
                hd_capture, hd_width, hd_height, 3000, hd_fallbacks
            ),
            "max": profile_entry(
                max_mode, max_mode.width, max_mode.height, max_bitrate
            ),
            "custom": profile_entry(
                custom_capture,
                custom_capture.width,
                custom_capture.height,
                custom_bitrate_kbps,
            ),
        },
    }
    return data, warnings


def profile_path(name: str) -> Path:
    return config.camera_config_path(name)


def write_camera_profile(name: str, data: dict[str, Any], force: bool = False) -> Path:
    if not config.valid_camera_name(name):
        raise CameraToolError(
            f"Invalid camera profile name '{name}'; use letters, digits, '_' and '-'."
        )
    path = profile_path(name)
    if path.exists() and not force:
        raise CameraToolError(
            f"Camera profile '{name}' already exists at {path}. Use --force to overwrite."
        )
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            existing = None
        if isinstance(existing, dict) and isinstance(existing.get("device"), dict):
            current = data["device"]
            for os_name, device_value in existing["device"].items():
                if os_name not in current and os_name in ("windows", "linux"):
                    current[os_name] = device_value

    config.validate_camera_data(data, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{name}.", suffix=".json.tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.chmod(temp_name, 0o644)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return path


def device_by_index(devices: list[Device], index: int) -> Device:
    if index < 0 or index >= len(devices):
        raise CameraToolError(
            f"Camera index {index} was not found; detected {len(devices)} camera(s)."
        )
    return devices[index]


def print_devices(devices: list[Device]) -> None:
    if not devices:
        print("No cameras detected.")
        return
    print("Detected cameras:")
    for device in devices:
        print(f"  {device.index}: {device.name}")
        print(f"     device: {device.device}")
        if device.modes is not None:
            print(f"     modes: {format_modes(device.modes)}")


def profile_match(device_value: str, devices: list[Device]) -> str:
    needle = device_value.casefold()
    for device in devices:
        if (
            device.device.casefold() == needle
            or device.name.casefold() == needle
        ):
            return f"matches detected camera {device.index}"
    return "not detected"


def print_profiles(devices: list[Device]) -> None:
    names = config.list_camera_names()
    if not names:
        print("Camera profiles: none")
        return
    platform = config.current_platform()
    print("Camera profiles:")
    for name in names:
        try:
            data = config.load_camera(name)
        except config.ConfigError as exc:
            print(f"  {name}: INVALID ({exc})")
            continue
        device_value = data["device"].get(platform, "")
        profiles = ", ".join(data["profiles"])
        if device_value:
            print(
                f"  {name}: {platform}={device_value} "
                f"({profile_match(device_value, devices)}); profiles: {profiles}"
            )
        else:
            print(f"  {name}: no {platform} device; profiles: {profiles}")


def print_profile_preview(data: dict[str, Any], warnings: list[str]) -> None:
    print("Recommended profiles:")
    for name, profile in data["profiles"].items():
        capture = profile["capture"]
        output = profile["output"]
        print(
            f"  {name:<6} capture {capture['width']}x{capture['height']} "
            f"-> output {output['width']}x{output['height']}@{profile['fps']} "
            f"bitrate {profile['bitrate_kbps']} kbps"
        )
    for warning in warnings:
        print(f"Warning: {warning}", file=sys.stderr)


def parse_index(value: str) -> int:
    if not re.fullmatch(r"[0-9]+", value):
        raise CameraToolError("Camera index must be a non-negative number.")
    return int(value)


def argparse_index(value: str) -> int:
    try:
        return parse_index(value)
    except CameraToolError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def prompt(text: str) -> str:
    try:
        return input(text)
    except EOFError as exc:
        raise CameraToolError("Interactive input ended.") from exc


def suggest_profile_name() -> str:
    index = 1
    while profile_path(f"CAMERA-{index}").exists():
        index += 1
    return f"CAMERA-{index}"


def interactive_generate(data: dict[str, Any]) -> None:
    while True:
        suggestion = suggest_profile_name()
        raw_name = prompt(f"Profile name [{suggestion}]: ").strip() or suggestion
        if not config.valid_camera_name(raw_name):
            print("Use letters, digits, '_' and '-'.", file=sys.stderr)
            continue
        path = profile_path(raw_name)
        force = False
        if path.exists():
            answer = prompt(f"{path} exists. Overwrite? [y/N]: ").strip().lower()
            if answer not in ("y", "yes"):
                continue
            force = True
        try:
            written = write_camera_profile(raw_name, data, force=force)
        except (CameraToolError, config.ConfigError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            continue
        print(f"Wrote {written}")
        return


def interactive(devices: list[Device]) -> int:
    if not sys.stdin.isatty():
        raise CameraToolError(
            "Interactive mode requires a terminal; use --list, --probe, --print, "
            "or --generate."
        )
    print_devices(devices)
    if not devices:
        return 1
    while True:
        raw = prompt("Select camera index (blank to quit): ").strip()
        if not raw:
            return 0
        if not re.fullmatch(r"[0-9]+", raw):
            print("Enter a camera index.", file=sys.stderr)
            continue
        device = device_by_index(devices, int(raw))
        break

    modes = ensure_modes(device)
    print(f"Probing {device.name}: {format_modes(modes)}")
    data, warnings = build_camera_data(device)
    print_profile_preview(data, warnings)
    while True:
        action = prompt("[p]rint, [g]enerate, [q]uit: ").strip().lower()
        if action in ("q", "quit"):
            return 0
        if action in ("p", "print"):
            print(json.dumps(data, indent=2, ensure_ascii=False))
            continue
        if action in ("g", "generate"):
            interactive_generate(data)
            return 0
        print("Choose p, g, or q.", file=sys.stderr)


def parse_generate_args(values: list[str]) -> tuple[str, int]:
    if not values or len(values) > 2:
        raise CameraToolError("--generate expects NAME [INDEX].")
    name = values[0]
    index = 0
    if len(values) == 2:
        if not re.fullmatch(r"[0-9]+", values[1]):
            raise CameraToolError("--generate INDEX must be a non-negative number.")
        index = int(values[1])
    return name, index


def validate_custom_args(args: argparse.Namespace) -> None:
    if (args.width is None) != (args.height is None):
        raise CameraToolError("--width and --height must be used together.")
    for label, value in (
        ("--width", args.width),
        ("--height", args.height),
        ("--fps", args.fps),
        ("--bitrate", args.bitrate),
    ):
        if value is not None and value <= 0:
            raise CameraToolError(f"{label} must be positive.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Detect cameras and generate camera profile JSON files."
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--list", action="store_true", help="List cameras and profiles")
    actions.add_argument(
        "--probe", type=argparse_index, metavar="INDEX", help="Probe one camera"
    )
    actions.add_argument(
        "--print",
        dest="print_index",
        type=argparse_index,
        metavar="INDEX",
        help="Print generated JSON without writing a file",
    )
    actions.add_argument(
        "--generate",
        nargs="+",
        metavar="NAME",
        help="Generate NAME.json, optionally followed by a camera index",
    )
    actions.add_argument(
        "--device-index",
        type=argparse_index,
        metavar="INDEX",
        help="Print the device path/name for a camera index",
    )
    parser.add_argument("--width", type=int, help="Custom profile capture width")
    parser.add_argument("--height", type=int, help="Custom profile capture height")
    parser.add_argument("--fps", type=int, help="Custom profile FPS")
    parser.add_argument("--bitrate", type=int, help="Custom profile bitrate in kbps")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing profile")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        validate_custom_args(args)
        devices = detect_devices()

        if args.device_index is not None:
            device = device_by_index(devices, args.device_index)
            print(device.device)
            return 0

        if args.list:
            print_devices(devices)
            print_profiles(devices)
            return 0

        if args.probe is not None:
            device = device_by_index(devices, args.probe)
            modes = ensure_modes(device)
            print(f"{device.index}: {device.name}")
            print(f"device: {device.device}")
            print(f"modes: {format_modes(modes, limit=100)}")
            if not modes:
                print(
                    "Warning: no capture modes were detected; defaults will be used.",
                    file=sys.stderr,
                )
            return 0

        if args.print_index is not None:
            device = device_by_index(devices, args.print_index)
            data, warnings = build_camera_data(
                device,
                custom_width=args.width,
                custom_height=args.height,
                custom_fps=args.fps,
                custom_bitrate=args.bitrate,
            )
            for warning in warnings:
                print(f"Warning: {warning}", file=sys.stderr)
            print(json.dumps(data, indent=2, ensure_ascii=False))
            return 0

        if args.generate is not None:
            name, index = parse_generate_args(args.generate)
            device = device_by_index(devices, index)
            data, warnings = build_camera_data(
                device,
                custom_width=args.width,
                custom_height=args.height,
                custom_fps=args.fps,
                custom_bitrate=args.bitrate,
            )
            for warning in warnings:
                print(f"Warning: {warning}", file=sys.stderr)
            written = write_camera_profile(name, data, force=args.force)
            print(f"Wrote {written}")
            return 0

        return interactive(devices)
    except (CameraToolError, config.ConfigError) as exc:
        print(f"camera: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
