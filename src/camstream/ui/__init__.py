"""camstream.ui — friendly skin: setup wizard, prompts, live dashboard.

The UI layer only reads/writes config and renders runtime status (P8). The
dashboard uses rich when available on a TTY and degrades to plain one-line
logs otherwise (--no-ui / non-TTY / redirected output = no ANSI codes).
"""

from .dashboard import (
    PlainDashboard,
    TableDashboard,
    dashboard_enabled,
    make_dashboard,
    process_rows,
)

__all__ = [
    "PlainDashboard",
    "TableDashboard",
    "dashboard_enabled",
    "make_dashboard",
    "process_rows",
]
