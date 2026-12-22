"""ffmpeg engine: subprocess argv builders only (P2 — frames never in Python).

Behavior baseline for v2: reproduces the *tested* legacy ffmpeg-engine CLI
semantics with clean supervision. See docs/ffmpeg-engine.md for the design
notes (rtp limitation, single-bind RX, tee multi-unicast).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from camstream.runtime.supervision import CompositeHandle, SupervisedProcess
from camstream.spec import RxSpec, TxSpec

from .rx import build_rx_argv, record_path_for
from .tx import describe_tx_processes


class FfmpegEngine:
    name = "ffmpeg"

    # -- tx --------------------------------------------------------------------

    def describe_tx_argv(self, spec: TxSpec) -> list[tuple[str, list[str]]]:
        return describe_tx_processes(spec)

    def build_tx(self, spec: TxSpec) -> CompositeHandle:
        processes = [
            SupervisedProcess(name, argv)
            for name, argv in self.describe_tx_argv(spec)
        ]
        return CompositeHandle(processes)

    # -- rx --------------------------------------------------------------------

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
            name = f"rx:{source_id}"
            processes.append(
                (
                    name,
                    build_rx_argv(source_id, spec.bind, port, display, record),
                )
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
