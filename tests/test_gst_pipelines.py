"""GStreamer pipeline builders: parse-launch smoke tests (no hardware).

Pipelines are validated with Gst.parse_launch — elements are built but never
set to PLAYING, so no camera/multicast is touched. NVMM strings are checked
textually unless Jetson elements exist.
"""

import pytest

from camstream.cameras import resolve_profile
from camstream.engines.gstreamer.gstcommon import (
    element_available,
    resolve_encoder,
)
from camstream.engines.gstreamer.rx import describe_rx_pipeline
from camstream.engines.gstreamer.tx import describe_tx_pipeline
from camstream.spec import SourceSpec

HD = resolve_profile(None, "hd")
TEST = SourceSpec(id="t1", type="test")
RTP = SourceSpec(id="go2", type="rtp", address="230.1.1.1", port=1720,
                 iface="enP8p1s0", latency_ms=10)
V4L2 = SourceSpec(id="video0", type="v4l2", device="/dev/video0")

gst = pytest.importorskip("gi")
from gi.repository import Gst  # noqa: E402

Gst.init(None)


def _assert_parses(launch: str):
    pipeline = Gst.parse_launch(launch)
    assert pipeline is not None
    pipeline.set_state(Gst.State.NULL)


def test_contract_tail_in_every_tx_pipeline():
    for source in (TEST, RTP, V4L2):
        launch = describe_tx_pipeline(source, HD, "auto", [("127.0.0.1", 1234)])
        assert "mpegtsmux alignment=7" in launch
        assert "udpsink host=127.0.0.1 port=1234 sync=false" in launch


def test_tx_test_pipeline_parses():
    _assert_parses(describe_tx_pipeline(TEST, HD, "auto", [("127.0.0.1", 1234)]))


def test_tx_rtp_pipeline_parses_and_is_passthrough():
    launch = describe_tx_pipeline(RTP, HD, "auto", [("127.0.0.1", 1234)])
    for marker in (
        "udpsrc address=230.1.1.1 port=1720",
        "multicast-iface=enP8p1s0",
        "buffer-size=524288",
        "application/x-rtp,media=video,clock-rate=90000,encoding-name=H264,payload=96",
        "rtpjitterbuffer latency=10 drop-on-latency=true",
        "rtph264depay",
    ):
        assert marker in launch, marker
    _assert_parses(launch)
    # passthrough: no encoder element in the rtp branch
    assert "x264enc" not in launch and "nvv4l2h264enc" not in launch


def test_tx_v4l2_x264_pipeline_parses():
    launch = describe_tx_pipeline(V4L2, HD, "x264enc", [("127.0.0.1", 1234)])
    assert "v4l2src device=/dev/video0" in launch
    assert "x264enc tune=zerolatency speed-preset=veryfast bframes=0" in launch
    assert "key-int-max=30" in launch and "bitrate=3000" in launch
    _assert_parses(launch)


def test_tx_multi_dest_tee_single_encode():
    launch = describe_tx_pipeline(
        TEST, HD, "auto", [("127.0.0.1", 1111), ("127.0.0.1", 2222)]
    )
    assert "tee name=t" in launch
    assert "udpsink host=127.0.0.1 port=1111" in launch
    assert "udpsink host=127.0.0.1 port=2222" in launch
    _assert_parses(launch)


def test_nv_pipeline_string_shape():
    # string shape must be checkable without Jetson elements present; the
    # builder itself raises an actionable error when the element is missing
    from camstream.engines.gstreamer.gstcommon import contract_tail
    from camstream.engines.gstreamer.tx import nv_branch

    launch = (
        f"v4l2src device=/dev/video0 ! "
        f"video/x-raw,width=1280,height=720,framerate=30/1 ! videoconvert ! "
        f"videoscale ! video/x-raw,width=1280,height=720,format=I420 ! "
        f"{nv_branch(HD)} ! {contract_tail([('127.0.0.1', 1234)])}"
    )
    assert "nvvidconv" in launch
    assert "video/x-raw(memory:NVMM),format=NV12" in launch
    # nvv4l2h264enc bitrate is bits/s
    assert "nvv4l2h264enc bitrate=3000000" in launch
    assert "iframeinterval=30" in launch
    if element_available("nvv4l2h264enc") and element_available("nvvidconv"):
        _assert_parses(launch)  # only on Jetson-class hosts


def test_encoder_auto_rule_here():
    # this host has no NV elements; auto must pick x264enc
    if not element_available("nvv4l2h264enc"):
        assert resolve_encoder("auto") == "x264enc"


class TestRxPipelines:
    def test_headless_fakesink(self):
        launch = describe_rx_pipeline(1234, "0.0.0.0", display=False, record_path=None)
        assert "udpsrc port=1234" in launch
        assert 'caps="video/mpegts,systemstream=true"' in launch
        assert "tsdemux" in launch and "fakesink" in launch
        _assert_parses(launch)

    def test_record_stream_copy(self, tmp_path):
        launch = describe_rx_pipeline(
            1234, "0.0.0.0", display=False, record_path=tmp_path / "t1.mp4"
        )
        assert "mp4mux" in launch and "filesink location=" in launch
        assert "-c copy" not in launch  # gst expresses copy by not encoding
        _assert_parses(launch)

    def test_display_decodes(self):
        launch = describe_rx_pipeline(1234, "0.0.0.0", display=True, record_path=None)
        assert "decodebin" in launch and "autovideosink sync=false" in launch

    def test_bind_address_applied(self):
        launch = describe_rx_pipeline(1234, "127.0.0.1", display=False, record_path=None)
        assert "address=127.0.0.1" in launch
