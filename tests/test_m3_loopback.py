"""M3 gate: CLI-level interactive control + cross-engine loopback integration.

Covers the 3b verification list at CLI fidelity:
- interactive select over control with advertised port map (gst fake sources)
- read-only viewer: `busy` on select, status still works, connection stays
- cross-engine: gst TX -> ffmpeg RX (record), ffmpeg TX -> gst RX
"""

import json
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not available",
)

try:
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst  # noqa: F401

    Gst.init(None)
    HAS_GST = True
except Exception:
    HAS_GST = False

SITE_TOML = (
    '[ports]\nmedia_base = 12350\ncontrol = 12356\n'
    '[tx]\nmode = "interactive"\nsources = ["t1", "go2"]\n'
    '[sources.t1]\ntype = "test"\n'
    '[sources.go2]\ntype = "rtp"\naddress = "230.1.1.1"\nport = 1720\n'
)


def _write_site(tmp_path: Path, control_port: int = 12356) -> str:
    cfg = tmp_path / "config" / "camera-stream.toml"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(
        SITE_TOML.replace("control = 12356", f"control = {control_port}"),
        encoding="utf-8",
    )
    return str(cfg)


def _popen(args, cwd):
    return subprocess.Popen(
        [sys.executable, "-m", "camstream", *args],
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def _stop(proc, timeout=15.0):
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    return proc.stdout.read() if proc.stdout else ""


@pytest.mark.skipif(not HAS_GST, reason="GStreamer/PyGObject unavailable")
def test_interactive_select_port_map_and_stop(tmp_path):
    site = _write_site(tmp_path, control_port=12366)
    tx = _popen(
        [
            "tx", "--engine", "gst", "--fake-sources", "go2",
            "--dest", "127.0.0.1", "--config", site,
        ],
        cwd=tmp_path,
    )
    time.sleep(2.0)
    rx = _popen(
        [
            "rx", "--tx-host", "127.0.0.1", "--source", "t1,go2",
            "--headless", "--engine", "gst", "--config", site,
        ],
        cwd=tmp_path,
    )
    time.sleep(7.0)
    rx_out = _stop(rx)
    tx_out = _stop(tx)

    # ready lists ids sorted (contract: port map is sort-based)
    assert "TX sources: go2, t1" in rx_out, f"ready/advertised map missing:\n{rx_out}"
    assert "active sources: t1, go2" in rx_out, f"select failed:\n{rx_out}"
    assert "frames=" in rx_out and "0" != rx_out.split("frames=")[1][:1], (
        f"no frames received:\n{rx_out}"
    )
    # port map advertised by TX must drive both RX binds (12350, 12351)
    assert rx.returncode == 0, f"rx failed:\n{rx_out}"
    assert tx.returncode == 0, f"tx failed:\n{tx_out}"
    assert "idle" in tx_out or "stopped" in tx_out


@pytest.mark.skipif(not HAS_GST, reason="GStreamer/PyGObject unavailable")
def test_viewer_is_readonly_but_connected(tmp_path):
    site = _write_site(tmp_path, control_port=12376)
    tx = _popen(
        [
            "tx", "--engine", "gst", "--fake-sources", "go2",
            "--dest", "127.0.0.1", "--config", site,
        ],
        cwd=tmp_path,
    )
    time.sleep(2.0)
    try:
        # controller: the first authenticated selecter wins the slot
        ctrl_sock = socket.create_connection(("127.0.0.1", 12376), timeout=5)
        ctrl_sock.settimeout(5)
        ctrl_file = ctrl_sock.makefile("r", encoding="utf-8", newline="\n")
        assert json.loads(ctrl_file.readline())["event"] == "ready"
        ctrl_sock.sendall(b'{"cmd":"select","sources":["t1"]}\n')
        status = json.loads(ctrl_file.readline())
        assert status["event"] == "status" and status["active"] == ["t1"]

        # latecomer: select answers busy, connection stays as a read-only viewer
        sock = socket.create_connection(("127.0.0.1", 12376), timeout=5)
        sock.settimeout(5)
        fileobj = sock.makefile("r", encoding="utf-8", newline="\n")
        ready = json.loads(fileobj.readline())
        assert ready["event"] == "ready"
        # contract: port map is sorted-id based -> go2 gets the base port
        assert ready["ports"] == {"go2": 12350, "t1": 12351}

        sock.sendall(b'{"cmd":"select","sources":["t1"]}\n')
        reply = json.loads(fileobj.readline())
        assert reply["event"] == "error" and reply["code"] == "busy", reply

        sock.sendall(b'{"cmd":"status"}\n')
        status = json.loads(fileobj.readline())
        assert status["event"] == "status" and status["active"] == ["t1"]

        sock.sendall(b'{"cmd":"ping"}\n')
        assert json.loads(fileobj.readline())["event"] == "pong"
        fileobj.close()
        sock.close()
        ctrl_file.close()
        ctrl_sock.close()
    finally:
        _stop(tx)


@pytest.mark.skipif(not HAS_GST, reason="GStreamer/PyGObject unavailable")
def test_cross_engine_gst_tx_ffmpeg_rx_record(tmp_path):
    site = _write_site(tmp_path)
    port = 12360
    rx = _popen(
        [
            "rx", "--listen", "--source", "t1", "--port", str(port),
            "--headless", "--record", "{source}.mp4",
            "--record-dir", str(tmp_path / "rec"),
            "--engine", "ffmpeg", "--config", site,
        ],
        cwd=tmp_path,
    )
    time.sleep(2.0)
    tx = _popen(
        [
            "tx", "--engine", "gst", "--source", "t1", "--no-control",
            "--dest", f"127.0.0.1:{port}", "--config", site,
        ],
        cwd=tmp_path,
    )
    time.sleep(6.0)
    tx_out = _stop(tx)
    rx_out = _stop(rx)
    assert tx.returncode == 0, f"gst tx failed:\n{tx_out}"
    assert rx.returncode == 0, f"ffmpeg rx failed:\n{rx_out}"

    rec = tmp_path / "rec" / "t1.mp4"
    assert rec.exists() and rec.stat().st_size > 10_000
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=codec_name,width,height", "-of", "json", str(rec)],
        capture_output=True, text=True, timeout=60,
    )
    stream = json.loads(probe.stdout)["streams"][0]
    assert stream["codec_name"] == "h264"
    assert (stream["width"], stream["height"]) == (1280, 720)


@pytest.mark.skipif(not HAS_GST, reason="GStreamer/PyGObject unavailable")
def test_cross_engine_ffmpeg_tx_gst_rx(tmp_path):
    site = _write_site(tmp_path)
    port = 12361
    rx = _popen(
        [
            "rx", "--listen", "--source", "t1", "--port", str(port),
            "--headless", "--engine", "gst", "--config", site,
        ],
        cwd=tmp_path,
    )
    time.sleep(2.0)
    tx = _popen(
        [
            "tx", "--engine", "ffmpeg", "--source", "t1", "--no-control",
            "--dest", f"127.0.0.1:{port}", "--config", site,
        ],
        cwd=tmp_path,
    )
    time.sleep(6.0)
    tx_out = _stop(tx)
    rx_out = _stop(rx)
    assert tx.returncode == 0, f"ffmpeg tx failed:\n{tx_out}"
    assert rx.returncode == 0, f"gst rx failed:\n{rx_out}"
    # gst headless counts decoded-incoming buffers at h264parse
    frames = int(rx_out.split("frames=")[1].split()[0])
    assert frames > 100, f"gst rx received too few buffers: {frames}"
