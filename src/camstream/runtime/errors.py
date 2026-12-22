"""Error -> hint mapping foundation (full UX discipline arrives in M5).

Scan engine stderr tails for known failure patterns and attach one
actionable hint each. Used by the CLI run loops when a process fails.
"""

from __future__ import annotations

HINTS: list[tuple[str, str]] = [
    (
        "Address already in use",
        "UDP port busy: another process holds it — choose another port "
        "(--port / --source-port ID=PORT) or stop the other process.",
    ),
    (
        "Permission denied",
        "bind rejected: close the firewall/port or run from a permitted user.",
    ),
    (
        "No such file or directory",
        "device/input path not found — check it exists (see: camstream "
        "cameras list).",
    ),
    (
        "Device or resource busy",
        "camera busy: another process is using it — close it and retry.",
    ),
    (
        "Invalid data found",
        "input is not a valid stream on that port — confirm TX is running "
        "and the port matches the port map (camstream tx --print-port-map).",
    ),
    (
        "Connection refused",
        "destination refused the connection — check the address/port.",
    ),
    (
        "Network is unreachable",
        "no route to destination — check the link/IP configuration.",
    ),
    (
        "Unknown input format",
        "camera did not accept the requested capture format — try another "
        "profile or generate one from a probe (camstream cameras gen).",
    ),
]


def hint_for_stderr(text: str) -> str | None:
    """Return the first actionable hint matching an ffmpeg stderr tail."""
    for needle, hint in HINTS:
        if needle.lower() in text.lower():
            return hint
    return None
