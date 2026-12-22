"""Dashboard renderers — skin only (P8): they render rows, they own nothing.

Two implementations with one interface:

- :class:`TableDashboard` — rich Live table (rich is pure Python, works on
  Windows Terminal / PowerShell / cmd; imported lazily so a missing rich
  never breaks streaming)
- :class:`PlainDashboard` — throttled one-line-per-second printer; used when
  rich is absent, ``--no-ui`` was passed, or stdout is not a TTY (redirect- /
  CI-safe: plain output contains no ANSI codes)

``make_dashboard()`` picks the implementation.
"""

from __future__ import annotations

import sys
import time
from typing import Any, Callable, Sequence

PLAIN_INTERVAL_S = 1.0


class TableDashboard:
    """rich.Live table; rows are plain string lists, refreshed on render()."""

    def __init__(self, title: str, columns: Sequence[str], file: Any = None):
        from rich.console import Console
        from rich.live import Live
        from rich.table import Table

        self._live_cls = Live
        self._table_cls = Table
        self._console = Console(file=file) if file is not None else Console()
        self.title = title
        self.columns = list(columns)
        self._rows: list[list[str]] = []
        self._live: Any = None

    def _build_table(self) -> Any:
        table = self._table_cls(title=self.title)
        for column in self.columns:
            table.add_column(column)
        for row in self._rows:
            table.add_row(*[str(cell) for cell in row])
        return table

    def __enter__(self) -> "TableDashboard":
        self._live = self._live_cls(
            self._build_table(),
            refresh_per_second=4,
            transient=False,
            console=self._console,
        )
        self._live.start()
        return self

    def render(self, rows: Sequence[Sequence[Any]]) -> None:
        self._rows = [list(map(str, row)) for row in rows]
        if self._live is not None:
            self._live.update(self._build_table())

    def __exit__(self, *exc_info) -> None:
        if self._live is not None:
            self._live.stop()
        self._live = None


class PlainDashboard:
    """Throttled plain printer: identical information, no ANSI codes."""

    def __init__(self, title: str, columns: Sequence[str]):
        self.title = title
        self.columns = list(columns)
        self._last_print = 0.0

    def __enter__(self) -> "PlainDashboard":
        return self

    def render(self, rows: Sequence[Sequence[Any]]) -> None:
        now = time.monotonic()
        if now - self._last_print < PLAIN_INTERVAL_S:
            return
        self._last_print = now
        for row in rows:
            cells = [f"{name}={value}" for name, value in zip(self.columns, row)]
            print(f"[{self.title}] " + " ".join(str(cell) for cell in cells), flush=True)

    def __exit__(self, *exc_info) -> None:
        pass


def dashboard_enabled(no_ui: bool = False, stream: Any = None) -> bool:
    """True when the rich table may render (TTY + rich available + not --no-ui)."""
    if no_ui:
        return False
    stream = stream if stream is not None else sys.stdout
    if not stream.isatty():
        return False
    try:
        import rich  # noqa: F401

        return True
    except ImportError:
        return False


def make_dashboard(
    title: str,
    columns: Sequence[str],
    no_ui: bool = False,
    stream: Any = None,
) -> Any:
    """Pick TableDashboard or PlainDashboard per environment."""
    if dashboard_enabled(no_ui=no_ui, stream=stream):
        try:
            return TableDashboard(title, columns, file=stream)
        except Exception:
            pass
    return PlainDashboard(title, columns)


def process_rows(status: dict[str, Any]) -> list[list[Any]]:
    """Rows for the tx/rx process table from a CompositeHandle status."""
    rows: list[list[Any]] = []
    for proc in status.get("processes", []):
        stats = proc.get("stats", {})
        rows.append(
            [
                proc.get("name", "-"),
                proc.get("state", "-"),
                stats.get("frame", "-"),
                stats.get("fps", "-"),
                stats.get("bitrate_kbps", "-"),
            ]
        )
    return rows


def process_columns() -> list[str]:
    return list(PROCESS_COLUMNS)


PROCESS_COLUMNS = ["source", "state", "frame", "fps", "kbps"]
