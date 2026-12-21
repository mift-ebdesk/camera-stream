"""GStreamer receive pipeline for one MPEG-TS/H.264 source."""

from __future__ import annotations

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst


def build_pipeline(
    source: str,
    bind: str,
    port: int,
    headless: bool,
    record_path: str | None,
) -> Gst.Pipeline:
    """Build one dynamic TS-demux pipeline with optional decode and recording."""
    pipeline = Gst.Pipeline.new(f"rx-{source}")
    if pipeline is None:
        raise RuntimeError(f"cannot create {source} pipeline")

    def add(factory: str, name: str) -> Gst.Element:
        element = Gst.ElementFactory.make(factory, name)
        if element is None:
            raise RuntimeError(f"required GStreamer element '{factory}' is missing")
        pipeline.add(element)
        return element

    udpsrc = add("udpsrc", f"udp-{source}")
    udpsrc.set_property("address", bind)
    udpsrc.set_property("port", port)
    udpsrc.set_property("buffer-size", 524288)
    caps = Gst.Caps.from_string(
        "video/mpeg,systemstream=(boolean)true,packetsize=(int)188"
    )
    udpsrc.set_property("caps", caps)
    demux = add("tsdemux", f"demux-{source}")
    demux.set_property("latency", 100)
    if not udpsrc.link(demux):
        raise RuntimeError(f"cannot link UDP source for {source}")

    queue = add("queue", f"h264-queue-{source}")
    parser = add("h264parse", f"h264-parser-{source}")
    parser.set_property("config-interval", -1)
    tee = add("tee", f"tee-{source}")

    def on_pad_added(_demux: Gst.Element, pad: Gst.Pad) -> None:
        caps_now = pad.get_current_caps() or pad.query_caps(None)
        if caps_now is None or not caps_now.get_size():
            return
        if not caps_now.get_structure(0).get_name().startswith("video/x-h264"):
            return
        sink = queue.get_static_pad("sink")
        if sink is not None and not sink.is_linked():
            result = pad.link(sink)
            if result != Gst.PadLinkReturn.OK:
                print(f"[rx] failed to link {source} H.264 stream: {result}", flush=True)

    demux.connect("pad-added", on_pad_added)
    if not queue.link(parser) or not parser.link(tee):
        raise RuntimeError(f"cannot link H.264 path for {source}")

    display_queue = add("queue", f"display-queue-{source}")
    decoder = add("decodebin", f"decoder-{source}")
    convert = add("videoconvert", f"convert-{source}")
    sink = add("fakesink" if headless else "autovideosink", f"sink-{source}")
    if headless:
        sink.set_property("sync", False)
    else:
        sink.set_property("sync", False)
    if not tee.link(display_queue) or not display_queue.link(decoder):
        raise RuntimeError(f"cannot link decode path for {source}")
    if not convert.link(sink):
        raise RuntimeError(f"cannot link display sink for {source}")

    def on_decoded_pad(_decoder: Gst.Element, pad: Gst.Pad) -> None:
        caps_now = pad.get_current_caps() or pad.query_caps(None)
        if caps_now is None or not caps_now.get_size():
            return
        if not caps_now.get_structure(0).get_name().startswith("video/x-raw"):
            return
        target = convert.get_static_pad("sink")
        if target is not None and not target.is_linked():
            pad.link(target)

    decoder.connect("pad-added", on_decoded_pad)

    if record_path:
        record_queue = add("queue", f"record-queue-{source}")
        record_parser = add("h264parse", f"record-parser-{source}")
        mux = add("mp4mux", f"mp4mux-{source}")
        file_sink = add("filesink", f"file-{source}")
        file_sink.set_property("location", record_path)
        file_sink.set_property("sync", False)
        if not tee.link(record_queue) or not record_queue.link(record_parser):
            raise RuntimeError(f"cannot link recording path for {source}")
        if not record_parser.link(mux) or not mux.link(file_sink):
            raise RuntimeError(f"cannot link MP4 muxer for {source}")

    return pipeline
