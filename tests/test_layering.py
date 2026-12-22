"""P7 layering: camstream.tools may import stdlib + config + contract only."""

import ast
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "src" / "camstream" / "tools"

ALLOWED_CAMSTREAM = {"camstream.config", "camstream.contract", "camstream"}
ALLOWED_RELATIVE_PACKAGES = {"speedtest"}  # intra-tools relative imports


def _imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def _is_allowed(module: str) -> bool:
    root = module.split(".")[0]
    if root in sys.stdlib_module_names:
        return True
    if module in ALLOWED_CAMSTREAM:
        return True
    if module.startswith("camstream.config") or module.startswith("camstream.contract"):
        return True
    # relative imports inside the tools package (from . import core, etc.)
    if module.startswith("camstream.tools"):
        return True
    return False


def test_tools_layering_rule():
    offenders: dict[str, set[str]] = {}
    for path in TOOLS.rglob("*.py"):
        bad = {m for m in _imports_of(path) if not _is_allowed(m)}
        if bad:
            offenders[str(path.relative_to(TOOLS))] = bad
    assert offenders == {}, (
        "P7: tools may import only stdlib + camstream.config + camstream.contract "
        f"(+ relative tools imports); offenders: {offenders}"
    )


def test_tools_import_no_heavy_third_party():
    # explicit belt-and-braces: the classic offenders
    for path in TOOLS.rglob("*.py"):
        modules = _imports_of(path)
        for banned in ("numpy", "cv2", "av", "rich", "gst"):
            assert banned not in modules, f"{path}: tools must not import {banned}"
