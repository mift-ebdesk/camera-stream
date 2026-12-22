"""`camstream doctor` — report, plan, or apply environment fixes.

- default        : read-only report
- --plan         : print the fix commands without running them (what-if)
- --fix          : confirm (unless --yes), apply, re-verify
- --json         : machine-readable output for any of the above
"""

from __future__ import annotations

import argparse
import json
import sys

from camstream.runtime.doctor import (
    CheckResult,
    apply_fixes,
    fix_plan,
    plan_commands,
    run_checks,
    summary,
)

MARKS = {"ok": "[ ok ]", "warn": "[warn]", "fail": "[FAIL]", "info": "[info]"}


def _render(checks: list[CheckResult]) -> None:
    for check in checks:
        mark = MARKS.get(check.state, "[ ?? ]")
        line = f"{mark} {check.label}"
        if check.detail:
            line += f" — {check.detail}"
        print(line)
        if check.hint:
            print(f"        hint: {check.hint}")


def _plan_lines(plan: dict, commands: list[list[str]]) -> list[str]:
    lines: list[str] = []
    if not commands:
        lines.append("no fixes needed")
        return lines
    if plan["apt"]:
        lines.append("apt packages : " + " ".join(plan["apt"]))
    if plan["winget"]:
        lines.append("winget       : " + " ".join(plan["winget"]))
    if plan["pip"]:
        lines.append("pip          : " + " ".join(plan["pip"]))
    for note in plan["notes"]:
        lines.append(f"note         : {note}")
    lines.append("")
    for argv in commands:
        lines.append(f"  $ {' '.join(argv)}")
    return lines


def cmd_doctor(args: argparse.Namespace) -> int:
    checks = run_checks(getattr(args, "engine", "auto"), getattr(args, "config", None))
    stats = summary(checks)
    plan = fix_plan(checks)
    commands = plan_commands(plan)

    # ---- --plan: print the commands, run nothing ------------------------------
    if getattr(args, "plan", False):
        lines = _plan_lines(plan, commands)
        if getattr(args, "json", False):
            print(json.dumps({"plan": plan, "commands": commands}, indent=2))
        else:
            print("camera-stream fix plan (nothing will be executed):")
            for line in lines:
                print(line)
        return stats["exit_code"]

    # ---- --fix: confirm, apply, re-verify --------------------------------------
    if getattr(args, "fix", False):
        if not commands:
            print("nothing to fix")
            return 0
        if not getattr(args, "yes", False) and not sys.stdin.isatty():
            print(
                "doctor --fix needs confirmation: pass --yes for non-interactive "
                "runs, or review first with `camstream doctor --plan`",
                file=sys.stderr,
            )
            return 2
        if not getattr(args, "yes", False):
            print("perintah yang akan dijalankan:")
            for argv in commands:
                print(f"  $ {' '.join(argv)}")
            answer = input("jalankan? [y/N]: ").strip().lower()
            if answer not in ("y", "yes"):
                print("dibatalkan — lihat dulu dengan `camstream doctor --plan`")
                return 1

        print(f"menjalankan {len(commands)} perintah perbaikan ...")
        results = apply_fixes(plan)
        for argv, code in results:
            mark = "ok" if code == 0 else f"exit {code}"
            print(f"  [{mark}] {' '.join(argv)}")

        checks = run_checks(getattr(args, "engine", "auto"), getattr(args, "config", None))
        stats = summary(checks)
        print()
        _render(checks)
        print(
            f"\nsummary: {stats['passed']} ok, {stats['warnings']} warnings, "
            f"{stats['failed']} failed (critical)"
        )
        return stats["exit_code"]

    # ---- default: report ---------------------------------------------------------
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
                            "fix": c.fix,
                        }
                        for c in checks
                    ],
                    "summary": stats,
                },
                indent=2,
            )
        )
        return stats["exit_code"]

    _render(checks)
    print(
        f"\nsummary: {stats['passed']} ok, {stats['warnings']} warnings, "
        f"{stats['failed']} failed (critical)"
    )
    if commands:
        print(
            f"{len(commands)} fix command(s) available — review with "
            f"`camstream doctor --plan`, apply with `camstream doctor --fix`"
        )
    return stats["exit_code"]
