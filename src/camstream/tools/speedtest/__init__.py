"""`camstream speedtest` — VDLT throughput test (protocol byte-exact with the
legacy tools/speedtest; wire format untouched).

Role dispatch: `camstream speedtest tx|rx [flags]` — the role parsers live in
tx.py / rx.py (legacy flag names kept: --peer, --rate, --rate-mode,
--auto-policy, --reverse/--no-reverse, --port, --duration, --plain).
"""

import sys

from . import rx, tx


def run(args) -> int:
    argv = list(getattr(args, "speedtest_args", []) or [])
    if not argv or argv[0] in ("-h", "--help"):
        print(
            "usage: camstream speedtest tx|rx [flags]\n"
            "  tx      transmit test traffic (modes: speedtest, monitor)\n"
            "  rx      receive test traffic and report\n"
            "  try: camstream speedtest tx --help",
            file=sys.stderr,
        )
        return 2
    role, rest = argv[0], argv[1:]
    if role == "tx":
        return tx.main(rest)
    if role == "rx":
        return rx.main(rest)
    print(
        f"unknown speedtest role {role!r}; valid: tx, rx", file=sys.stderr
    )
    return 2
