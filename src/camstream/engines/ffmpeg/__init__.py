"""ffmpeg engine: subprocess argv builders only (P2 — frames never in Python).

Behavior baseline for v2: reproduces the *tested* legacy ffmpeg-engine CLI
semantics with clean supervision. Per-source building
(``build_tx_source`` / ``build_rx_source``) exists so the M3 control channel
can start/stop individual sources; ``build_tx`` / ``build_rx`` compose all
sources for the static path.

See docs/ffmpeg-engine.md for design notes (rtp limitation, single-bind RX,
tee multi-unicast).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from camstream.runtime.supervision import CompositeHandle, SupervisedProcess
from camstream.spec import ResolvedProfile, RxSpec, SourceSpec, TxSpec

from .rx import build_rx_argv, record_path_for
from .tx import build_tx_argv, describe_tx_processes


class FfmpegEngine:
    name = "ffmpeg"

    # -- tx --------------------------------------------------------------------

    def describe_tx_source(
        self,
        source: SourceSpec,
        resolved: ResolvedProfile,
        destinations: Sequence[tuple[str, int]],
        broadcast: bool = False,
    ) -> tuple[str, list[str]]:
        """(name, argv) for one source's process — spawn and print-argv both
        go through here, so they cannot drift."""
        dests = list(destinations)
        name = f"tx:{source.id}"
        return name, build_tx_argv(source, resolved, dests, broadcast)

    def build_tx_source(
        self,
        source: SourceSpec,
        resolved: ResolvedProfile,
        destinations: Sequence[tuple[str, int]],
        broadcast: bool = False,
    ) -> CompositeHandle:
        name, argv = self.describe_tx_source(source, resolved, destinations, broadcast)
        return CompositeHandle([SupervisedProcess(name, argv)])

    def describe_tx_argv(self, spec: TxSpec) -> list[tuple[str, list[str]]]:
        return describe_tx_processes(spec)

    def build_tx(self, spec: TxSpec) -> CompositeHandle:
        processes = [
            SupervisedProcess(name, argv)
            for name, argv in self.describe_tx_argv(spec)
        ]
        return CompositeHandle(processes)

    # -- rx --------------------------------------------------------------------

    def describe_rx_source(
        self,
        source_id: str,
        port: int,
        bind: str,
        display: bool,
        record_path: Path | None,
    ) -> tuple[str, list[str]]:
        name = f"rx:{source_id}"
        return name, build_rx_argv(source_id, bind, port, display, record_path)

    def build_rx_source(
        self,
        source_id: str,
        port: int,
        bind: str,
        display: bool,
        record_path: Path | None,
    ) -> CompositeHandle:
        name, argv = self.describe_rx_source(source_id, port, bind, display, record_path)
        return CompositeHandle([SupervisedProcess(name, argv)])

    def describe_rx_argv(self, spec: RxSpec) -> list[tuple[str, list[str]]]:
        if spec.mode != "listen":
            raise NotImplementedError(
                "interactive RX arrives with M3 (control channel)"
            )
        assert spec.port_map is not None
        processes: list[tuple[str, list[str]]] = []
        for source_id in spec.sources:
            port = spec.port_map[source_id]
            record = record_path_for(
                source_id, spec.record_template, Path(spec.record_dir)
            )
            if record is not None:
                record.parent.mkdir(parents=True, exist_ok=True)
            display = not spec.headless
            processes.append(
                self.describe_rx_source(source_id, port, spec.bind, display, record)
            )
        return processes

    def build_rx(self, spec: RxSpec) -> CompositeHandle:
        processes = [
            SupervisedProcess(name, argv)
            for name, argv in self.describe_rx_argv(spec)
        ]
        return CompositeHandle(processes)

    # -- introspection -----------------------------------------------------------

    def __repr__(self) -> str:  # pragma: no cover
        return f"FfmpegEngine(name={self.name!r})"

    def describe(self) -> dict[str, Any]:
        return {"engine": self.name, "binary": "ffmpeg (PATH)"}
