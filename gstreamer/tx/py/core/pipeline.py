"""GStreamer pipeline assembly for the contract tail."""

from __future__ import annotations

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst

from core.config import OutputPlan
from sources.base import Source


def tail_description(plan: OutputPlan) -> str:
    """Return the shared MPEG-TS/UDP tail for one output plan."""
    targets = plan.targets
    if not targets:
        raise ValueError("output plan has no targets")
    if plan.broadcast or len(targets) == 1:
        host, port = targets[0]
        # mpegtsmux alignment=7 emits 7 x 188 = 1316-byte TS datagrams,
        # matching the contract's pkt_size=1316.
        return (
            f"mpegtsmux alignment=7 ! udpsink host={host} port={port} sync=false"
        )
    parts = ["mpegtsmux alignment=7 ! tee name=t"]
    for host, port in targets:
        parts.append(
            f"t. ! queue ! udpsink host={host} port={port} sync=false"
        )
    return " ".join(parts)


def build_description(source: Source, plan: OutputPlan) -> str:
    return f"{source.pipeline_head()} ! {tail_description(plan)}"


def build_pipeline(source: Source, plan: OutputPlan) -> Gst.Pipeline:
    description = build_description(source, plan)
    try:
        pipeline = Gst.parse_launch(description)
    except Exception as exc:  # GLib.GError and parsing problems
        raise RuntimeError(
            f"failed to create {source.id} pipeline: {exc}"
        ) from exc
    if not isinstance(pipeline, Gst.Pipeline):
        raise RuntimeError(f"failed to create {source.id} pipeline")
    return pipeline
