"""Shared CLI run loop for streaming roles (tx / rx).

Watches a CompositeHandle: live dashboard (rich table, or throttled plain
lines when rich is absent / --no-ui / output redirected), early-exit
detection with actionable hints (runtime.errors), graceful Ctrl+C stop.
"""

from __future__ import annotations

import time

from camstream.ui.dashboard import (
    PROCESS_COLUMNS,
    make_dashboard,
    process_rows,
)
from camstream.runtime.errors import hint_for_stderr

POLL_S = 1.0

TERMINAL_STATES = ("exited", "failed")


def _clean_end(proc: dict) -> bool:
    """True when a 'failed' process actually ended because upstream stopped.

    Static RX hits the UDP socket read timeout once the TX goes away; ffmpeg
    reports it as an error (exit 1) after writing the trailer. That is a
    normal end of stream, not a failure.
    """
    tail = "\n".join(proc.get("stderr_tail", [])).lower()
    return "connection timed out" in tail


def run_streaming(label: str, handle, no_ui: bool = False) -> int:
    dashboard = make_dashboard(label, PROCESS_COLUMNS, no_ui=no_ui)
    handle.start()
    print(f"{label}: running — press Ctrl+C to stop")
    started = time.monotonic()
    failure: dict | None = None

    try:
        with dashboard:
            while True:
                time.sleep(POLL_S)
                status = handle.status()
                processes = status.get("processes", [])
                states = [proc["state"] for proc in processes]
                dashboard.render(process_rows(status))

                if processes and all(state in TERMINAL_STATES for state in states):
                    # "failed" = real crash; all-"exited" = normal completion
                    failure = (
                        status
                        if any(p["state"] == "failed" for p in processes)
                        else None
                    )
                    break
    except KeyboardInterrupt:
        print(f"\n{label}: stopping...")

    handle.stop()
    status = handle.status()

    if failure is not None:
        failed = [p for p in failure.get("processes", []) if p["state"] == "failed"]
        if failed and all(_clean_end(p) for p in failed):
            print(f"{label}: stream ended (upstream stopped / input timeout)")
            for proc in status.get("processes", []):
                stats = proc.get("stats", {})
                print(f"  [{proc['name']}] frames={stats.get('frame', '-')}")
            return 0
        print(f"{label}: process(es) exited early:")
        for proc in failure.get("processes", []):
            if proc["state"] == "failed":
                tail = "\n    ".join(proc.get("stderr_tail", []))
                print(f"  [{proc['name']}] exit={proc['exit_code']}")
                if tail:
                    print(f"    stderr: {tail}")
                hint = hint_for_stderr("\n".join(proc.get("stderr_tail", [])))
                if hint:
                    print(f"  hint: {hint}")
        return 1

    elapsed = time.monotonic() - started
    for proc in status.get("processes", []):
        stats = proc.get("stats", {})
        print(
            f"  [{proc['name']}] {proc['state']} "
            f"frames={stats.get('frame', '-')} exit={proc.get('exit_code')}"
        )
    print(f"{label}: stopped after {elapsed:.1f}s")
    return 0
