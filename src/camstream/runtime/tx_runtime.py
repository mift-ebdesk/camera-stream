"""TX runtime orchestrator: per-source lifecycle for the control channel.

The control server does not touch engines directly — it drives a TxRuntime,
which owns one handle per source. Engine-agnostic by construction: any
engine exposing ``build_tx_source`` works (both v2 engines do).
"""

from __future__ import annotations

import logging
from typing import Any, Sequence

from camstream.cameras import ResolvedProfile
from camstream.spec import ResolvedDest, SourceSpec

log = logging.getLogger("camstream.txruntime")


class TxRuntime:
    """Start/stop individual sources; report per-source status."""

    def __init__(
        self,
        engine: Any,
        sources: Sequence[SourceSpec],
        resolved_profiles: dict[str, ResolvedProfile],
        port_map: dict[str, int],
        destinations: Sequence[ResolvedDest],
        broadcast: bool = False,
    ):
        self.engine = engine
        self.sources = {s.id: s for s in sources}
        self.resolved_profiles = resolved_profiles
        self.port_map = dict(port_map)
        self.destinations = list(destinations)
        self.broadcast = broadcast
        self._handles: dict[str, Any] = {}
        self._errors: dict[str, str] = {}

    # -- destination resolution per source ---------------------------------------

    def _destinations_for(self, source_id: str) -> list[tuple[str, int]]:
        fallback_port = self.port_map[source_id]
        dests: list[tuple[str, int]] = []
        for dest in self.destinations:
            port = dest.port if dest.port is not None else fallback_port
            dests.append((dest.ip, port))
        return dests

    def _resolved_for(self, source: SourceSpec) -> ResolvedProfile:
        resolved = self.resolved_profiles.get(source.id)
        if resolved is None:
            from camstream.cameras import resolve_profile

            resolved = resolve_profile(None, "hd")
        return resolved

    # -- lifecycle ---------------------------------------------------------------

    def start_sources(self, ids: list[str]) -> tuple[list[str], dict[str, str]]:
        """Start newly requested sources; returns (started, errors)."""
        started: list[str] = []
        errors: dict[str, str] = {}
        for sid in ids:
            source = self.sources.get(sid)
            if source is None:
                errors[sid] = "unknown source (not configured on this TX)"
                continue
            if sid in self._handles:
                # already running; treat as started (idempotent select)
                started.append(sid)
                continue
            try:
                handle = self.engine.build_tx_source(
                    source,
                    self._resolved_for(source),
                    self._destinations_for(sid),
                    self.broadcast,
                )
                handle.start()
            except Exception as exc:
                log.warning("source %s failed to start: %s", sid, exc)
                errors[sid] = str(exc)
                continue
            self._handles[sid] = handle
            self._errors.pop(sid, None)
            started.append(sid)
        return started, errors

    def stop_sources(self, ids: list[str]) -> list[str]:
        stopped: list[str] = []
        for sid in ids:
            handle = self._handles.pop(sid, None)
            if handle is not None:
                handle.stop()
                stopped.append(sid)
        return stopped

    def stop_all(self) -> list[str]:
        return self.stop_sources(list(self._handles.keys()))

    # -- introspection -------------------------------------------------------------

    def active_ids(self) -> list[str]:
        return list(self._handles.keys())

    def per_source_status(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for sid, handle in self._handles.items():
            state = handle.status().get("state", "unknown")
            out[sid] = "streaming" if state == "running" else state
        for sid, message in self._errors.items():
            out[sid] = f"error"
        return out

    def overall_state(self) -> str:
        return "streaming" if self._handles else "idle"

    def status(self) -> dict[str, Any]:
        return {
            "state": self.overall_state(),
            "active": self.active_ids(),
            "ports": dict(self.port_map),
            "per_source": self.per_source_status(),
        }

    def note_error(self, sid: str, message: str) -> None:
        self._errors[sid] = message
