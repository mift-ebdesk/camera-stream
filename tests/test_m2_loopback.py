"""M2 gate: live ffmpeg loopback integration (tx -> rx record, relay).

Runs the real CLI end-to-end on loopback only, matching the M0 baseline
(30 fps @ 720p hd profile, stream-copy record). Skipped when ffmpeg is not
installed. Ports use the 12340-12350 range to avoid dev clashes.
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

SITE_TOML = (
    '[ports]\nmedia_base = 12340\ncontrol = 12346\n'
    '[tx]\nmode = "static"\nsources = ["t1"]\n'
    '[sources.t1]\ntype = "test"\n'
)


def _write_site(tmp_path: Path) -> str:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = cfg_dir / "camera-stream.toml"
    cfg_path.write_text(SITE_TOML, encoding="utf-8")
    return str(cfg_path)


def _cli(args: list[str]) -> list[str]:
    return [sys.executable, "-m", "camstream", *args]


def _popen(args: list[str], cwd: Path) -> subprocess.Popen:
    return subprocess.Popen(
        _cli(args),
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def _stop(proc: subprocess.Popen, timeout: float = 15.0) -> str:
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    return proc.stdout.read() if proc.stdout else ""


def _ffprobe_stream(path: Path) -> dict:
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            "stream=codec_name,width,height,avg_frame_rate,nb_read_frames",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    return json.loads(probe.stdout)["streams"][0]


def _fps(avg_frame_rate: str) -> float:
    num, _, den = avg_frame_rate.partition("/")
    return float(num) / float(den or 1)


def test_tx_rx_loopback_record(tmp_path: Path):
    site = _write_site(tmp_path)
    port = 12340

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
            "tx", "--source", "t1", "--no-control",
            "--dest", f"127.0.0.1:{port}",
            "--engine", "ffmpeg", "--config", site,
        ],
        cwd=tmp_path,
    )
    time.sleep(7.0)

    tx_out = _stop(tx)
    rx_out = _stop(rx)
    assert tx.returncode == 0, f"tx failed:\n{tx_out}"
    assert rx.returncode == 0, f"rx failed:\n{rx_out}"
    assert "frames=" in tx_out, f"no tx summary:\n{tx_out}"

    rec = tmp_path / "rec" / "t1.mp4"
    assert rec.exists(), f"recording missing:\nrx out:\n{rx_out}"
    assert rec.stat().st_size > 10_000, "recording suspiciously small"

    stream = _ffprobe_stream(rec)
    assert stream["codec_name"] == "h264"
    assert (stream["width"], stream["height"]) == (1280, 720)
    fps = _fps(stream["avg_frame_rate"])
    assert fps > 20, f"loopback fps {fps} below acceptance (>20)"
    # measured frame count sanity: ~7 s at ~30 fps
    assert int(stream["nb_read_frames"]) > 140


def test_multi_dest_tee_both_receive(tmp_path: Path):
    site = _write_site(tmp_path)
    ports = [12341, 12342]
    receivers = []
    for port in ports:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
        sock.settimeout(2.0)
        receivers.append(sock)

    tx = _popen(
        [
            "tx", "--source", "t1", "--no-control",
            "--dest", f"127.0.0.1:{ports[0]},127.0.0.1:{ports[1]}",
            "--engine", "ffmpeg", "--config", site,
        ],
        cwd=tmp_path,
    )
    try:
        counts = [0, 0]
        deadline = time.monotonic() + 6.0
        while time.monotonic() < deadline and min(counts) < 60:
            for index, sock in enumerate(receivers):
                try:
                    data, _ = sock.recvfrom(65535)
                    if len(data) == 1316:
                        counts[index] += 1
                except socket.timeout:
                    pass
    finally:
        _stop(tx)
        for sock in receivers:
            sock.close()

    assert min(counts) >= 60, f"tee fan-out short: {counts}"
    assert max(counts) < min(counts) * 2, f"fan-out unbalanced: {counts}"


def test_dry_run_print_argv_is_contract_exact(tmp_path: Path):
    site = _write_site(tmp_path)
    proc = subprocess.run(
        _cli(
            [
                "tx", "--dry-run", "--print-argv", "--source", "t1",
                "--dest", "127.0.0.1:12343", "--engine", "ffmpeg",
                "--config", site,
            ]
        ),
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0
    argv_line = [line for line in proc.stdout.splitlines() if line.startswith("tx:t1:")]
    assert argv_line, proc.stdout
    joined = argv_line[0]
    for marker in (
        "libx264",
        "-pix_fmt yuv420p",
        "-bf 0",
        "-map 0:v:0",
        "-f mpegts",
        "-muxdelay 0",
        "udp://127.0.0.1:12343?pkt_size=1316",
    ):
        assert marker in joined, marker


def test_relay_forwards_via_cli(tmp_path: Path):
    site = _write_site(tmp_path)
    listen, dest_port = 12344, 12345
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    rx.bind(("127.0.0.1", dest_port))
    rx.settimeout(2.0)

    relay = _popen(
        [
            "relay", "--source", f"127.0.0.1:{listen}",
            "--dest", f"127.0.0.1:{dest_port}",
            "--engine", "ffmpeg", "--config", site,
        ],
        cwd=tmp_path,
    )
    sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    ts_packet = bytes([0x47]) + bytes(187)
    valid = ts_packet * 7
    try:
        time.sleep(1.5)  # relay binds
        for _ in range(10):
            sender.sendto(valid, ("127.0.0.1", listen))
        got = 0
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and got < 10:
            try:
                data, _ = rx.recvfrom(65535)
                if data == valid:
                    got += 1
            except socket.timeout:
                pass
        assert got == 10, f"relay forwarded {got}/10"
    finally:
        _stop(relay)
        sender.close()
        rx.close()
