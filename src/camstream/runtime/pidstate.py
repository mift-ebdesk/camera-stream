"""Instance state registry: pidfiles for the start/stop/status verbs.

State lives next to the config: ``<config dir>/run/<role>.json`` with the
pid, start time and the streamed source ids. Direct `camstream tx` runs do
not write state — only the verb-managed `camstream start` does.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

STATE_DIRNAME = "run"


def state_dir(config_path: str | None = None) -> Path:
    if config_path:
        base = Path(config_path).expanduser().parent
    else:
        base = Path.cwd() / "config"
    return base / STATE_DIRNAME


def state_file(role: str, config_path: str | None = None) -> Path:
    return state_dir(config_path) / f"{role}.json"


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        return False
    except OSError:
        return False


def write_state(
    role: str,
    pid: int,
    config_path: str | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    path = state_file(role, config_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "role": role,
        "pid": pid,
        "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
        **(extra or {}),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def read_state(role: str, config_path: str | None = None) -> dict[str, Any] | None:
    path = state_file(role, config_path)
    if not path.is_file():
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    pid = state.get("pid")
    if not isinstance(pid, int) or not pid_alive(pid):
        # stale state from a crashed run
        try:
            path.unlink()
        except OSError:
            pass
        return None
    return state


def clear_state(role: str, config_path: str | None = None) -> None:
    try:
        state_file(role, config_path).unlink()
    except OSError:
        pass
