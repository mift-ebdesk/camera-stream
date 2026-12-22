"""`camstream doctor` — render health checks (plain or --json)."""

from __future__ import annotations

import argparse
import json

from camstream.runtime.doctor import run_checks, summary

MARKS = {"ok": "[ ok ]", "warn": "[warn]", "fail": "[FAIL]", "info": "[info]"}


def cmd_doctor(args: argparse.Namespace) -> int:
    checks = run_checks(
        getattr(args, "engine", "auto"), getattr(args, "config", None)
    )
    stats = summary(checks)

    if getattr(args, "json", False):
        print(
            json.dumps(
                {
                    "checks": [
                        {
                            "id": c.id,
                            "label": c.label,
                            "state": c.state,
                            "critical": c.critical,
                            "detail": c.detail,
                            "hint": c.hint,
                        }
                        for c in checks
                    ],
                    "summary": stats,
                },
                indent=2,
            )
        )
        return stats["exit_code"]

    for check in checks:
        mark = MARKS.get(check.state, "[ ?? ]")
        line = f"{mark} {check.label}"
        if check.detail:
            line += f" — {check.detail}"
        print(line)
        if check.hint:
            print(f"        hint: {check.hint}")
    print(
        f"\nsummary: {stats['passed']} ok, {stats['warnings']} warnings, "
        f"{stats['failed']} failed (critical)"
    )
    if stats["failed"]:
        print("fix the failed checks above, then re-run camstream doctor")
    return stats["exit_code"]
