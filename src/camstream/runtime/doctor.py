"""Doctor checks: environment health with actionable hints.

Each check returns a :class:`CheckResult`; the CLI renders them (plain text
or ``--json``). Exit code = number of failed *critical* checks (capped 125).
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Any, Callable

from camstream.cameras import enumerate_cameras
from camstream.config.loader import ConfigError, load_config
from camstream.contract import DEFAULT_MEDIA_BASE_PORT
from camstream.engines.base import detect_engine
from camstream.engines.gstreamer.gstcommon import element_available


@dataclass
class CheckResult:
    id: str
    label: str
    state: str  # "ok" | "warn" | "fail" | "info"
    critical: bool = True
    detail: str = ""
    hint: str | None = None


def _ffmpeg_version() -> str | None:
    binary = shutil.which("ffmpeg")
    if not binary:
        return None
    try:
        out = subprocess.run(
            [binary, "-version"], capture_output=True, text=True, timeout=10
        ).stdout
        return out.splitlines()[0] if out else "unknown version"
    except (OSError, subprocess.TimeoutExpired):
        return "unknown version"


def run_checks(engine: str = "auto", config_path: str | None = None) -> list[CheckResult]:
    checks: list[CheckResult] = []

    # --- python ------------------------------------------------------------
    ok = sys.version_info >= (3, 10)
    checks.append(
        CheckResult(
            "python",
            "Python >= 3.10",
            "ok" if ok else "fail",
            critical=True,
            detail=sys.version.split()[0],
            hint=None if ok else "run with Python 3.10 or newer",
        )
    )

    # --- config ------------------------------------------------------------
    try:
        _, path = load_config(config_path)
        checks.append(
            CheckResult("config", "config file", "ok", critical=False, detail=str(path))
        )
    except ConfigError as exc:
        first_line = str(exc).splitlines()[0]
        checks.append(
            CheckResult(
                "config",
                "config file",
                "warn",
                critical=False,
                detail=first_line,
                hint="copy config/camera-stream.toml.example and adjust per device",
            )
        )

    # --- engine resolution ---------------------------------------------------
    try:
        resolved = detect_engine(engine)
        checks.append(
            CheckResult(
                "engine",
                f"engine ({engine})",
                "ok",
                critical=True,
                detail=resolved,
            )
        )
    except Exception as exc:  # EngineUnavailable
        checks.append(
            CheckResult("engine", f"engine ({engine})", "fail", critical=True,
                        detail=str(exc))
        )
        resolved = None

    # --- ffmpeg --------------------------------------------------------------
    version = _ffmpeg_version()
    ffmpeg_critical = resolved == "ffmpeg" or engine == "ffmpeg"
    checks.append(
        CheckResult(
            "ffmpeg",
            "ffmpeg binary",
            "ok" if version else ("fail" if ffmpeg_critical else "warn"),
            critical=ffmpeg_critical,
            detail=version or "not found on PATH",
            hint=None if version else "Ubuntu/Debian: sudo apt install ffmpeg; Windows: winget install Gyan.FFmpeg",
        )
    )

    # --- gstreamer -------------------------------------------------------------
    gst_ok = True
    try:
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst

        Gst.init(None)
        detail = f"PyGObject + GStreamer {Gst.version_string()}"
    except Exception as exc:
        gst_ok = False
        detail = str(exc) or "import failed"
    gst_critical = resolved == "gst" or engine == "gst"
    checks.append(
        CheckResult(
            "gst-binding",
            "GStreamer (PyGObject)",
            "ok" if gst_ok else ("fail" if gst_critical else "warn"),
            critical=gst_critical,
            detail=detail,
            hint=None if gst_ok else (
                "Ubuntu/Debian: sudo apt install python3-gi gir1.2-gstreamer-1.0 "
                "gstreamer1.0-plugins-{base,good,bad,ugly}"
            ),
        )
    )

    # --- gst elements -----------------------------------------------------------
    if gst_ok:
        nv_available = element_available("nvv4l2h264enc")
        elements = [
            ("x264enc", True),
            ("tsdemux", True),
            ("udpsrc", True),
            ("udpsink", True),
            ("mp4mux", True),
        ]
        for name, critical in elements:
            available = element_available(name)
            checks.append(
                CheckResult(
                    f"gst-{name}",
                    f"element {name}",
                    "ok" if available else ("fail" if critical else "warn"),
                    critical=critical,
                    detail="available" if available else "missing",
                    hint=None if available else (
                        "gstreamer1.0-plugins-ugly (x264enc) / -bad (tsdemux, mp4mux)"
                    ),
                )
            )
        if nv_available:
            checks.append(
                CheckResult(
                    "gst-nv",
                    "element nvv4l2h264enc",
                    "info",
                    critical=False,
                    detail="available — auto encoder will pick NVMM hardware; "
                    "NOTE: the NVMM path is untested on real Jetson hardware",
                )
            )
        else:
            checks.append(
                CheckResult(
                    "gst-nv",
                    "element nvv4l2h264enc",
                    "warn",
                    critical=False,
                    detail="absent — encode stays software (x264enc); "
                    "the NVMM path is untested on real Jetson hardware",
                    hint="expected on non-Jetson hosts; on Jetson install JetPack GStreamer plugins",
                )
            )

    # --- camera devices ---------------------------------------------------------
    try:
        cameras = enumerate_cameras()
        checks.append(
            CheckResult(
                "cameras",
                "camera devices",
                "ok" if cameras else "warn",
                critical=False,
                detail=", ".join(cam.device for cam in cameras) or "none detected",
                hint=None if cameras else "attach a camera (v4l-utils improves enumeration)",
            )
        )
    except Exception as exc:
        checks.append(
            CheckResult("cameras", "camera devices", "warn", critical=False,
                        detail=f"probe failed: {exc}")
        )

    # --- media port availability ---------------------------------------------------
    media_base = DEFAULT_MEDIA_BASE_PORT
    try:
        cfg, _ = load_config(config_path)
        media_base = int(cfg["ports"]["media_base"])
    except (ConfigError, KeyError, ValueError):
        pass
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.bind(("127.0.0.1", media_base))
        checks.append(
            CheckResult(
                "port",
                f"media port {media_base}",
                "ok",
                critical=False,
                detail="bindable on 127.0.0.1",
            )
        )
    except OSError as exc:
        checks.append(
            CheckResult(
                "port",
                f"media port {media_base}",
                "warn",
                critical=False,
                detail=f"bind failed: {exc}",
                hint="another process holds the port; pick another base with --port",
            )
        )
    finally:
        probe.close()

    return checks


def summary(checks: list[CheckResult]) -> dict[str, Any]:
    failed = [c for c in checks if c.state == "fail" and c.critical]
    return {
        "passed": len([c for c in checks if c.state == "ok"]),
        "failed": len(failed),
        "warnings": len([c for c in checks if c.state == "warn"]),
        "exit_code": min(len(failed), 125),
    }
