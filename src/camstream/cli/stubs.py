"""Tool commands that land in M4 (doctor, speedtest, udpcheck).

Stubs raise :class:`StubCommand` so the CLI surface is complete and honest
from M1 onward — the error message points at the milestone that delivers it.
"""

from __future__ import annotations

import argparse


class StubCommand(Exception):
    """A command that is intentionally not implemented yet."""


def cmd_doctor(args: argparse.Namespace) -> int:
    raise StubCommand("doctor lands in M4 — see tasks/m4-tools.md")


def cmd_speedtest(args: argparse.Namespace) -> int:
    raise StubCommand("speedtest lands in M4 — see tasks/m4-tools.md")


def cmd_udpcheck(args: argparse.Namespace) -> int:
    raise StubCommand("udpcheck lands in M4 — see tasks/m4-tools.md")
