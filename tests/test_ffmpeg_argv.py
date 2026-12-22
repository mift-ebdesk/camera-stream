"""ffmpeg engine argv builders: contract markers, tee, limitations, equality."""

from pathlib import Path

import pytest

from camstream.cameras import resolve_profile
from camstream.engines.ffmpeg import FfmpegEngine
from camstream.engines.ffmpeg.rx import build_rx_argv, record_path_for
from camstream.engines.ffmpeg.tx import (
    TxArgvError,
    build_tx_argv,
    describe_tx_processes,
)
from camstream.spec import ResolvedDest, SourceSpec, TxSpec

HD = resolve_profile(None, "hd")
TEST = SourceSpec(id="t1", type="test")
V4L2 = SourceSpec(id="video0", type="v4l2", device="/dev/video0")
RTP = SourceSpec(id="go2", type="rtp", address="230.1.1.1", port=1720)


class TestTxArgv:
    def test_legacy_contract_markers(self):
        argv = build_tx_argv(TEST, HD, [("127.0.0.1", 1234)])
        joined = " ".join(argv)
        # exact markers from legacy TX.md acceptance
        for marker in (
            "libx264",
            "-pix_fmt yuv420p",
            "-bf 0",
            "-sc_threshold 0",
            "-map 0:v:0",
            "-f mpegts",
            "-muxdelay 0",
            "udp://127.0.0.1:1234?pkt_size=1316",
        ):
            assert marker in joined, marker

    def test_bitrate_and_gop(self):
        argv = build_tx_argv(TEST, HD, [("127.0.0.1", 1234)])
        assert argv[argv.index("-g") + 1] == "30"
        assert argv[argv.index("-b:v") + 1] == "3000k"
        assert argv[argv.index("-maxrate") + 1] == "3000k"

    def test_broadcast_param(self):
        argv = build_tx_argv(TEST, HD, [("192.168.1.255", 1234)], broadcast=True)
        assert argv[-1] == "udp://192.168.1.255:1234?pkt_size=1316&broadcast=1"

    def test_multi_dest_uses_tee_single_encode(self):
        argv = build_tx_argv(TEST, HD, [("127.0.0.1", 1111), ("127.0.0.1", 2222)])
        tee = argv[argv.index("tee") + 1]
        assert "udp://127.0.0.1:1111?pkt_size=1316" in tee
        assert "udp://127.0.0.1:2222?pkt_size=1316" in tee
        assert "|" in tee and "onfail=ignore" in tee
        # contract: one encode — exactly one libx264 block
        assert " ".join(argv).count("libx264") == 1

    def test_rtp_rejected_with_hint(self):
        with pytest.raises(TxArgvError, match="gstreamer"):
            build_tx_argv(RTP, HD, [("127.0.0.1", 1234)])

    def test_v4l2_input(self):
        argv = build_tx_argv(V4L2, HD, [("127.0.0.1", 1234)])
        joined = " ".join(argv)
        assert "-f v4l2" in joined and "/dev/video0" in joined
        assert "-video_size 1280x720" in joined and "-framerate 30" in joined
        assert "-re" not in argv  # v4l2 is realtime by itself

    def test_test_source_lavfi(self):
        argv = build_tx_argv(TEST, HD, [("127.0.0.1", 1234)])
        joined = " ".join(argv)
        assert "-re" in argv and "-f lavfi" in joined
        assert "testsrc2=size=1280x720:rate=30" in joined

    def test_progress_pipe(self):
        argv = build_tx_argv(TEST, HD, [("127.0.0.1", 1234)])
        assert "-progress" in argv and "pipe:1" in argv and "-nostats" in argv


class TestDescribeBuildEquality:
    """--dry-run --print-argv cannot drift from what actually spawns."""

    def _spec(self, sources, port_map):
        return TxSpec(
            engine="ffmpeg",
            sources=sources,
            port_map=port_map,
            base_port=1234,
            destinations=[ResolvedDest(ip="127.0.0.1")],
            broadcast=False,
            mode="static",
            control_port=1236,
            idle_timeout=5.0,
            token=None,
            max_mbps=24,
            guard_ok=True,
            guard_message="",
            config_path="",
        )

    def test_build_spawns_exactly_described_argv(self, monkeypatch):
        captured: list[tuple[str, list[str]]] = []

        class FakeProc:
            def __init__(self, name, argv, on_stderr_line=None):
                captured.append((name, argv))
                self.argv = argv

            def start(self):
                pass

            def stop(self):
                pass

            def status(self):
                return {}

            def wait(self, timeout=None):
                return 0

        monkeypatch.setattr("camstream.engines.ffmpeg.SupervisedProcess", FakeProc)
        spec = self._spec([TEST], {"t1": 1234})
        described = describe_tx_processes(spec)
        FfmpegEngine().build_tx(spec)
        assert captured == described

    def test_dest_port_falls_back_to_map(self):
        spec = self._spec([TEST], {"t1": 1234})
        described = describe_tx_processes(spec)
        assert "udp://127.0.0.1:1234?pkt_size=1316" in described[0][1]


class TestRxArgv:
    def test_input_has_socket_timeout_f2(self):
        argv = build_rx_argv("t1", "0.0.0.0", 1234, display=False, record_path=None)
        input_url = argv[argv.index("-i") + 1]
        assert "timeout=2000000" in input_url
        assert input_url.startswith("udp://0.0.0.0:1234?")

    def test_headless_no_record_discards(self):
        argv = build_rx_argv("t1", "0.0.0.0", 1234, display=False, record_path=None)
        assert "-f" in argv and "null" in argv
        assert "-c" in argv and "copy" in argv  # no decode

    def test_display_and_record_single_bind(self):
        argv = build_rx_argv(
            "t1", "127.0.0.1", 1234, display=True, record_path=Path("/tmp/rec/t1.mp4")
        )
        joined = " ".join(argv)
        assert "-f mp4" in joined and "-c copy" in joined
        assert "-f sdl" in joined  # display decodes inside the C process
        assert joined.count("udp://") == 1  # exactly one bind

    def test_record_template_substitution(self):
        assert record_path_for("go2", "{source}.mp4", Path("/tmp/rec")) == Path(
            "/tmp/rec/go2.mp4"
        )
        assert record_path_for("t1", None, Path("/tmp/rec")) is None
