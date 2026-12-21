"""P6 lint: no link/vendor symbols in the package source."""

from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "camstream"

FORBIDDEN = ("vdlink",)


@pytest.mark.parametrize("symbol", FORBIDDEN)
def test_no_forbidden_symbols(symbol):
    offenders = [
        str(path.relative_to(SRC))
        for path in SRC.rglob("*.py")
        if symbol in path.read_text(encoding="utf-8").lower()
    ]
    assert offenders == [], f"{symbol!r} must not appear in source (P6): {offenders}"
