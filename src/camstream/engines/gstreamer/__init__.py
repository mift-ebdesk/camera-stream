"""GStreamer engine: pipelines via PyGObject — the Jetson-primary engine.

Frames never enter Python (P2): launch strings are parsed by
``Gst.parse_launch`` and supervised by polling handles. NVMM hardware encode
(`nvv4l2h264enc`) is selected by ``--encoder auto`` when the Jetson elements
exist — that path ships marked **untested on real Jetson** (matrix cell in
ARCHITECTURE section 15).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from camstream.cameras import ResolvedProfile
from camstream.runtime.supervision import CompositeHandle
from camstream.spec import RxSpec, SourceSpec, TxSpec

from .handle import GstSourceHandle
from .rx import describe_rx_pipeline, record_path_for
from .tx import describe_tx_processes


class GStreamerEngine:
    name = "gst"

    # -- tx --------------------------------------------------------------------

    def describe_tx_source(
        self,
        source: SourceSpec,
        resolved: ResolvedProfile,
        destinations: Sequence[tuple[str, int]],
        broadcast: bool = False,
    ) -> tuple[str, str]:
        launch = self.describe_tx_pipeline(source, resolved, destinations, broadcast)
        return f"tx:{source.id}", launch

    def describe_tx_pipeline(
        self,
        source: SourceSpec,
        resolved: ResolvedProfile,
        destinations: Sequence[tuple[str, int]],
        broadcast: bool = False,
    ) -> str:
        from .tx import describe_tx_pipeline as build

        return build(source, resolved, source.encoder, destinations, broadcast)

    def build_tx_source(
        self,
        source: SourceSpec,
        resolved: ResolvedProfile,
        destinations: Sequence[tuple[str, int]],
        broadcast: bool = False,
    ) -> CompositeHandle:
        name, launch = self.describe_tx_source(source, resolved, destinations, broadcast)
        return CompositeHandle([GstSourceHandle(name, launch, "h264parse")])

    def describe_tx_argv(self, spec: TxSpec) -> list[tuple[str, str]]:
        return describe_tx_processes(spec)

    def build_tx(self, spec: TxSpec) -> CompositeHandle:
        handles = [
            CompositeHandle([GstSourceHandle(name, launch, "h264parse")])
            for name, launch in describe_tx_processes(spec)
        ]
        return CompositeHandle(
            [proc for handle in handles for proc in handle.processes]
        )

    # -- rx --------------------------------------------------------------------

    def describe_rx_source(
        self,
        source_id: str,
        port: int,
        bind: str,
        display: bool,
        record_path: Path | None,
    ) -> tuple[str, str]:
        name = f"rx:{source_id}"
        return name, describe_rx_pipeline(port, bind, display, record_path)

    def build_rx_source(
        self,
        source_id: str,
        port: int,
        bind: str,
        display: bool,
        record_path: Path | None,
    ) -> CompositeHandle:
        name, launch = self.describe_rx_source(source_id, port, bind, display, record_path)
        return CompositeHandle([GstSourceHandle(name, launch, "h264parse")])

    def describe_rx_argv(self, spec: RxSpec) -> list[tuple[str, str]]:
        if spec.mode != "listen":
            raise NotImplementedError(
                "interactive RX arrives with the control channel (this milestone)"
            )
        assert spec.port_map is not None
        processes: list[tuple[str, str]] = []
        for source_id in spec.sources:
            record = record_path_for(
                source_id, spec.record_template, Path(spec.record_dir)
            )
            if record is not None:
                record.parent.mkdir(parents=True, exist_ok=True)
            processes.append(
                self.describe_rx_source(
                    source_id, spec.port_map[source_id], spec.bind,
                    not spec.headless, record,
                )
            )
        return processes

    def build_rx(self, spec: RxSpec) -> CompositeHandle:
        handles = []
        for source_id in spec.sources:
            record = record_path_for(
                source_id, spec.record_template, Path(spec.record_dir)
            )
            if record is not None:
                record.parent.mkdir(parents=True, exist_ok=True)
            handles.append(
                self.build_rx_source(
                    source_id,
                    spec.port_map[source_id],
                    spec.bind,
                    not spec.headless,
                    record,
                )
            )
        return CompositeHandle(
            [proc for handle in handles for proc in handle.processes]
        )

    # -- introspection -----------------------------------------------------------

    def __repr__(self) -> str:  # pragma: no cover
        return f"GStreamerEngine(name={self.name!r})"

    def describe(self) -> dict[str, Any]:
        from .gstcommon import resolve_encoder

        return {
            "engine": self.name,
            "resolved_encoder": resolve_encoder("auto"),
        }
