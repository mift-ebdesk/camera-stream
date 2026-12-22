"""Doctor: environment checks with structured, applicable fixes.

One source of truth for "is this host ready, and what exactly makes it
ready". Each :class:`CheckResult` may carry a ``fix`` dict:

    {"apt": [...], "winget": [...], "pip": [...], "note": "..."}

- `camstream doctor`        -> report only (read-only, always safe)
- `camstream doctor --plan` -> print the fix commands without running them
- `camstream doctor --fix`  -> confirm, apply them, re-verify

The install scripts (`scripts/install.sh` / `install.ps1`) are thin
bootstraps: they only solve the chicken-and-egg (find Python, pip-install
camstream — no venv by design) and then delegate everything else to
`doctor --fix`. No second copy of the dependency list exists anywhere;
`pyproject.toml` is the pip truth, this module is the system-package truth.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from camstream import __version__
from camstream.cameras import enumerate_cameras
from camstream.config.loader import ConfigError, load_config
from camstream.contract import DEFAULT_MEDIA_BASE_PORT
from camstream.engines.base import detect_engine
from camstream.engines.gstreamer.gstcommon import element_available

MIN_PYTHON = (3, 10)
MIN_FFMPEG = (4, 0)  # -progress pipe + tee onfail=ignore
MIN_GST = (1, 14)  # mpegtsmux alignment / x264enc zerolatency properties

Runner = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


def _default_runner(argv: list[str]) -> "subprocess.CompletedProcess[str]":
    return subprocess.run(
        argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600
    )


def platform_kind() -> str:
    system = platform.system()
    if system == "Windows":
        return "windows"
    if system == "Linux":
        return "jetson" if is_jetson() else "linux"
    return system.lower()


def is_jetson() -> bool:
    if Path("/etc/nv_tegra_release").exists():
        return True
    model = Path("/proc/device-tree/model")
    try:
        return (
            model.exists()
            and "nvidia" in model.read_text(encoding="utf-8", errors="ignore").lower()
        )
    except OSError:
        return False


def is_root() -> bool:
    return os.name == "posix" and os.geteuid() == 0


def apt(packages: list[str], note: str | None = None) -> dict[str, Any]:
    fix: dict[str, Any] = {"apt": list(packages)}
    if note:
        fix["note"] = note
    return fix


def winget(package: str, note: str | None = None) -> dict[str, Any]:
    fix: dict[str, Any] = {"winget": [package]}
    if note:
        fix["note"] = note
    return fix


@dataclass
class CheckResult:
    id: str
    label: str
    state: str  # "ok" | "warn" | "fail" | "info"
    critical: bool = True
    detail: str = ""
    hint: str | None = None
    fix: dict[str, Any] | None = None  # structured remediation (see module doc)


# ---------------------------------------------------------------------------
# probes
# ---------------------------------------------------------------------------


def _parse_version_tuple(text: str) -> tuple[int, ...] | None:
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    if not match:
        return None
    return tuple(int(part) for part in match.groups() if part)


def _ffmpeg_version() -> tuple[str | None, tuple[int, ...] | None]:
    binary = shutil.which("ffmpeg")
    if not binary:
        return None, None
    try:
        out = subprocess.run(
            [binary, "-version"], capture_output=True, text=True, timeout=10
        ).stdout
        first = out.splitlines()[0] if out else "unknown version"
        return first, _parse_version_tuple(first.replace("ffmpeg version", ""))
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return "unknown version", None


def _gst_binding() -> tuple[bool, str, tuple[int, ...] | None]:
    try:
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst

        Gst.init(None)
        version = tuple(Gst.version())[:3]
        return True, f"PyGObject + GStreamer {Gst.version_string()}", version
    except Exception as exc:  # ImportError / version / init failure
        return False, (str(exc) or "import failed"), None


def _pip_available() -> bool:
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "--version"],
            capture_output=True,
            text=True,
            timeout=30,
            stdin=subprocess.DEVNULL,
        )
        return proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _externally_managed() -> bool:
    """PEP 668 marker (Ubuntu 23+/Debian 12): system pip refuses installs."""
    if platform.system() == "Windows":
        return False
    try:
        import sysconfig

        marker = Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED"
        return marker.exists()
    except (ImportError, KeyError, OSError):
        return False


def _video_group_ok() -> bool:
    if os.name != "posix":
        return True
    if is_root():
        return True
    try:
        import grp

        return "video" in [grp.getgrgid(gid).gr_name for gid in os.getgroups()]
    except (ImportError, OSError):
        return True


# ---------------------------------------------------------------------------
# check suite
# ---------------------------------------------------------------------------


def run_checks(engine: str = "auto", config_path: str | None = None) -> list[CheckResult]:
    kind = platform_kind()
    checks: list[CheckResult] = []

    # --- python ----------------------------------------------------------------
    py_ok = sys.version_info >= MIN_PYTHON
    python_note = {
        "windows": "install Python 3.10+ from python.org or `winget install "
                   "Python.Python.3.12` (tick 'Add to PATH')",
        "jetson": "Python comes from JetPack: v2 needs JetPack 6 (Ubuntu 22.04, "
                  "Python 3.10); JetPack 5 ships Python 3.8 and is not supported",
    }.get(kind, "Ubuntu/Debian: sudo apt install python3 (3.10 or newer)")
    checks.append(
        CheckResult(
            "python", "Python >= 3.10", "ok" if py_ok else "fail", critical=True,
            detail=sys.version.split()[0],
            hint=None if py_ok else python_note,
        )
    )

    # --- pip ---------------------------------------------------------------------
    pip_ok = _pip_available()
    checks.append(
        CheckResult(
            "pip", "pip", "ok" if pip_ok else "fail", critical=True,
            detail="available" if pip_ok else "`python -m pip` not usable",
            hint=None if pip_ok else (
                "Windows: `py -m ensurepip --upgrade`"
                if kind == "windows"
                else "Ubuntu/Debian: sudo apt install python3-pip"
            ),
            fix=None if pip_ok else (
                winget("Python.Python.3.12", "re-run the installer with pip enabled")
                if kind == "windows"
                else apt(["python3-pip"])
            ),
        )
    )
    if pip_ok and _externally_managed():
        checks.append(
            CheckResult(
                "pip-policy", "pip policy (PEP 668)", "warn", critical=False,
                detail="system Python is externally managed; "
                       "`pip install --user` may be refused",
                hint="if refused: use `pipx install -e .` or pass "
                     "--break-system-packages (no venv by design)",
            )
        )

    # --- camstream command on PATH ---------------------------------------------------
    camstream_path = shutil.which("camstream")
    checks.append(
        CheckResult(
            "camstream", "camstream command on PATH", "ok" if camstream_path else "warn",
            critical=False,
            detail=camstream_path or "not on PATH",
            hint=None if camstream_path else (
                "add the user bin dir to PATH "
                f"(`{sys.executable} -m site --user-base`/bin or \\Scripts), "
                "or always run `python -m camstream ...`"
            ),
        )
    )

    # --- config -----------------------------------------------------------------------
    try:
        _, path = load_config(config_path)
        checks.append(CheckResult("config", "config file", "ok", critical=False, detail=str(path)))
    except ConfigError as exc:
        checks.append(
            CheckResult(
                "config", "config file", "warn", critical=False,
                detail=str(exc).splitlines()[0],
                hint="run `camstream setup` (guided) or copy "
                     "config/camera-stream.toml.example",
            )
        )

    # --- engine resolution -------------------------------------------------------------
    resolved: str | None
    try:
        resolved = detect_engine(engine)
        checks.append(
            CheckResult("engine", f"engine ({engine})", "ok", critical=True, detail=resolved)
        )
    except Exception as exc:  # EngineUnavailable
        resolved = None
        detail = str(exc).splitlines()[0]
        checks.append(
            CheckResult(
                "engine", f"engine ({engine})", "fail", critical=True, detail=detail,
                fix=winget("Gyan.FFmpeg", "install at least one engine")
                if kind == "windows"
                else apt(["ffmpeg", "gstreamer1.0-tools"], "install at least one engine"),
            )
        )

    # --- ffmpeg ---------------------------------------------------------------------------
    ffmpeg_line, ffmpeg_ver = _ffmpeg_version()
    ffmpeg_critical = resolved == "ffmpeg" or engine == "ffmpeg"
    if ffmpeg_line is None:
        checks.append(
            CheckResult(
                "ffmpeg", "ffmpeg binary", "fail" if ffmpeg_critical else "warn",
                critical=ffmpeg_critical, detail="not found on PATH",
                hint="Ubuntu/Debian: sudo apt install ffmpeg; "
                     "Windows: winget install Gyan.FFmpeg",
                fix=apt(["ffmpeg"]) if kind != "windows" else winget("Gyan.FFmpeg"),
            )
        )
    elif ffmpeg_ver is None or ffmpeg_ver[:2] < MIN_FFMPEG:
        checks.append(
            CheckResult(
                "ffmpeg", "ffmpeg binary", "warn", critical=False,
                detail=f"{ffmpeg_line} — older than {MIN_FFMPEG[0]}.{MIN_FFMPEG[1]}",
                hint="older ffmpeg may lack `-progress` / tee `onfail`; "
                     "upgrade if streaming fails",
            )
        )
    else:
        checks.append(
            CheckResult("ffmpeg", "ffmpeg binary", "ok", critical=ffmpeg_critical,
                        detail=ffmpeg_line)
        )

    # --- gstreamer binding -------------------------------------------------------------------
    gst_ok, gst_detail, gst_ver = _gst_binding()
    gst_critical = resolved == "gst" or engine == "gst"
    if kind == "windows" and not gst_ok:
        checks.append(
            CheckResult(
                "gst-binding", "GStreamer (PyGObject)", "warn", critical=False,
                detail="not available — Windows uses the ffmpeg engine",
                hint="no action needed; `--engine auto` falls back to ffmpeg on Windows",
            )
        )
    elif gst_ok:
        state = "ok"
        hint = None
        if gst_ver is not None and gst_ver[:2] < MIN_GST:
            state = "warn"
            hint = (f"GStreamer older than {MIN_GST[0]}.{MIN_GST[1]}; "
                    "some element properties may differ")
        checks.append(
            CheckResult("gst-binding", "GStreamer (PyGObject)", state,
                        critical=gst_critical, detail=gst_detail, hint=hint)
        )
    else:
        gst_packages = [
            "python3-gi", "gir1.2-gstreamer-1.0", "gstreamer1.0-tools",
            "gstreamer1.0-plugins-base", "gstreamer1.0-plugins-good",
            "gstreamer1.0-plugins-bad", "gstreamer1.0-plugins-ugly",
        ]
        checks.append(
            CheckResult(
                "gst-binding", "GStreamer (PyGObject)", "fail" if gst_critical else "warn",
                critical=gst_critical, detail=gst_detail,
                hint="Ubuntu/Debian/Jetson: sudo apt install " + " ".join(gst_packages),
                fix=apt(gst_packages),
            )
        )

    # --- gst elements --------------------------------------------------------------------------
    if gst_ok:
        element_fix = {
            "x264enc": ["gstreamer1.0-plugins-ugly"],
            "tsdemux": ["gstreamer1.0-plugins-bad"],
            "mp4mux": ["gstreamer1.0-plugins-bad"],
            "udpsrc": ["gstreamer1.0-plugins-base"],
            "udpsink": ["gstreamer1.0-plugins-base"],
        }
        for name in ("x264enc", "tsdemux", "udpsrc", "udpsink", "mp4mux"):
            available = element_available(name)
            checks.append(
                CheckResult(
                    f"gst-{name}", f"element {name}",
                    "ok" if available else ("fail" if gst_critical else "warn"),
                    critical=gst_critical,
                    detail="available" if available else "missing",
                    hint=None if available else (
                        f"Ubuntu/Debian: sudo apt install {' '.join(element_fix[name])}"
                    ),
                    fix=None if available else apt(element_fix[name]),
                )
            )
        nv_available = element_available("nvv4l2h264enc") and element_available("nvvidconv")
        nv_note = "the NVMM path is untested on real Jetson hardware"
        if nv_available:
            checks.append(
                CheckResult("gst-nv", "element nvv4l2h264enc", "info", critical=False,
                            detail=f"available — auto encoder picks NVMM hardware; NOTE: {nv_note}")
            )
        elif kind == "jetson":
            checks.append(
                CheckResult("gst-nv", "element nvv4l2h264enc", "warn", critical=False,
                            detail="absent — L4T 36.x does not ship the HW encode plugin; "
                                   "auto falls back to x264enc (software); "
                                   "go2 passthrough is unaffected (no encode)",
                            hint="the NVMM encoder plugin ships with DeepStream SDK or a separate "
                                 "NVIDIA package — verified absent on L4T r36.4.7 with "
                                 "nvidia-l4t-gstreamer only (2026-12-22)")
            )
        else:
            checks.append(
                CheckResult("gst-nv", "element nvv4l2h264enc", "warn", critical=False,
                            detail=f"absent — encode stays software (x264enc); {nv_note}",
                            hint="expected on non-Jetson hosts; on Jetson install the "
                                 "JetPack GStreamer plugins")
            )

    # --- camera tooling & permissions ---------------------------------------------------------------
    cameras = enumerate_cameras()
    checks.append(
        CheckResult(
            "cameras", "camera devices", "ok" if cameras else "warn", critical=False,
            detail=", ".join(cam.device for cam in cameras) or "none detected",
            hint=None if cameras else (
                "attach a camera, or install v4l-utils for richer enumeration"
            ),
            fix=apt(["v4l-utils"]) if (not cameras and kind != "windows") else None,
        )
    )
    if not _video_group_ok():
        checks.append(
            CheckResult(
                "video-group", "camera permission (video group)", "warn", critical=False,
                detail="current user is not in the 'video' group",
                hint="sudo usermod -aG video $USER  (then log out/in)",
            )
        )
    if kind != "windows" and shutil.which("v4l2-ctl") is None:
        checks.append(
            CheckResult(
                "v4l-utils", "v4l2-ctl", "warn", critical=False,
                detail="not installed — `camstream cameras gen` needs it to probe modes",
                fix=apt(["v4l-utils"]),
            )
        )

    # --- media port availability ----------------------------------------------------------------------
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
            CheckResult("port", f"media port {media_base}", "ok", critical=False,
                        detail="bindable on 127.0.0.1")
        )
    except OSError as exc:
        checks.append(
            CheckResult(
                "port", f"media port {media_base}", "warn", critical=False,
                detail=f"bind failed: {exc}",
                hint="another process holds the port; pick another base with --port",
            )
        )
    finally:
        probe.close()

    return checks


# ---------------------------------------------------------------------------
# plan + apply
# ---------------------------------------------------------------------------


def fix_plan(checks: list[CheckResult]) -> dict[str, Any]:
    """Aggregate structured fixes from checks that are not ok."""
    apt_pkgs: set[str] = set()
    winget_pkgs: set[str] = set()
    pip_pkgs: set[str] = set()
    notes: list[str] = []
    for check in checks:
        if check.state == "ok" or not check.fix:
            continue
        apt_pkgs.update(check.fix.get("apt", []))
        winget_pkgs.update(check.fix.get("winget", []))
        pip_pkgs.update(check.fix.get("pip", []))
        if check.fix.get("note"):
            notes.append(f"{check.label}: {check.fix['note']}")
    return {
        "apt": sorted(apt_pkgs),
        "winget": sorted(winget_pkgs),
        "pip": sorted(pip_pkgs),
        "notes": notes,
    }


def plan_commands(plan: dict[str, Any]) -> list[list[str]]:
    """Shell commands a `--fix` run would execute, in order."""
    commands: list[list[str]] = []
    if plan["apt"]:
        prefix = [] if is_root() else ["sudo"]
        commands.append([*prefix, "apt-get", "install", "-y", *plan["apt"]])
    for package in plan["winget"]:
        commands.append([
            "winget", "install", "--id", package, "-e", "--silent",
            "--accept-source-agreements", "--accept-package-agreements",
        ])
    if plan["pip"]:
        commands.append([sys.executable, "-m", "pip", "install", "--user", *plan["pip"]])
    return commands


def apply_fixes(
    plan: dict[str, Any], runner: Runner | None = None
) -> list[tuple[list[str], int]]:
    """Execute the plan; returns [(argv, returncode), ...]. Never raises."""
    runner = runner or _default_runner
    results: list[tuple[list[str], int]] = []
    for argv in plan_commands(plan):
        try:
            proc = runner(argv)
            results.append((argv, proc.returncode))
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(f"  ! {' '.join(argv)} -> {exc}")
            results.append((argv, 127))
    return results


def summary(checks: list[CheckResult]) -> dict[str, Any]:
    failed = [c for c in checks if c.state == "fail" and c.critical]
    plan = fix_plan(checks)
    return {
        "passed": len([c for c in checks if c.state == "ok"]),
        "failed": len(failed),
        "warnings": len([c for c in checks if c.state == "warn"]),
        "exit_code": min(len(failed), 125),
        "fixes_available": bool(plan_commands(plan)),
        "camstream_version": __version__,
        "platform": platform_kind(),
    }
