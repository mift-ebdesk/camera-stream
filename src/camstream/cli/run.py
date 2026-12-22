"""Shared CLI run loop for streaming roles (tx / rx).

Watches a CompositeHandle: periodic one-line progress reports, early-exit
detection with actionable hints (runtime.errors), graceful Ctrl+C stop.
"""

from __future__ import annotations

import time

from camstream.runtime.errors import hint_for_stderr

POLL_S = 1.0
REPORT_EVERY_S = 5.0

TERMINAL_STATES = ("exited", "failed")


CLEAN_END_MARKERS = ("connection timed out",)


def _clean_end(proc: dict) -> bool:
    """True when a 'failed' process actually ended because upstream stopped.

    Static RX hits the UDP socket read timeout once the TX goes away; ffmpeg
    reports it as an error (exit 1) after writing the trailer. That is a
    normal end of stream, not a failure.
    """
    tail = "\n".join(proc.get("stderr_tail", [])).lower()
    return any(marker in tail for marker in CLEAN_END_MARKERS)


def run_streaming(label: str, handle) -> int:
    handle.start()
    print(f"{label}: running — press Ctrl+C to stop")
    started = time.monotonic()
    last_report = started
    failure: dict | None = None

    try:
        while True:
            time.sleep(POLL_S)
            status = handle.status()
            processes = status.get("processes", [])
            states = [proc["state"] for proc in processes]

            now = time.monotonic()
            if now - last_report >= REPORT_EVERY_S:
                for proc in processes:
                    stats = proc.get("stats", {})
                    print(
                        f"  [{proc['name']}] {proc['state']} "
                        f"frame={stats.get('frame', '-')} "
                        f"fps={stats.get('fps', '-')} "
                        f"bitrate={stats.get('bitrate_kbps', '-')}k"
                    )
                last_report = now

            if processes and all(state in TERMINAL_STATES for state in states):
                # "failed" = real crash; all-"exited" = normal completion
                failure = (
                    status if any(p["state"] == "failed" for p in processes) else None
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
                print(
                    f"  [{proc['name']}] frames={stats.get('frame', '-')}"
                )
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
