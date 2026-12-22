"""P2 lint: video frame libraries must never be imported in the package."""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "camstream"

FRAME_LIBS = re.compile(r"^\s*(?:import\s+(?:av|cv2)|from\s+(?:av|cv2))\b", re.MULTILINE)


def test_no_frame_library_imports():
    offenders = [
        str(path.relative_to(SRC))
        for path in SRC.rglob("*.py")
        if FRAME_LIBS.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == [], (
        "P2: Python is the control plane only — av/cv2 (per-frame) are banned: "
        f"{offenders}"
    )
