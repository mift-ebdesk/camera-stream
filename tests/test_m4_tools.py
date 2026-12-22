"""M4: tools interop with the legacy tools (wire protocol byte-exact) and
doctor unit checks with injected failures."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PY = sys.executable

TS_PACKET = bytes([0x47]) + bytes(187)
VALID_DATAGRAM = TS_PACKET * 7  # 1316 bytes, VDLT-compatible framing


def _legacy_rx(port: int):
    return subprocess.Popen(
        [PY, str(REPO / "tools" / "speedtest" / "rx.py"), "--port", str(port),
         "--bind", "127.0.0.1", "--duration", "6"],
        cwd=str(REPO),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


def _legacy_tx(port: int, rate: str = "monitor", mbps: str = "6"):
    return subprocess.Popen(
        [PY, str(REPO / "tools" / "speedtest" / "tx.py"), "--peer", f"127.0.0.1:{port}",
         "--bind", "127.0.0.1", "--mode", rate, "--rate", mbps, "--duration", "3"],
        cwd=str(REPO),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


def _new_cli(args):
    return subprocess.Popen(
        [PY, "-m", "camstream", *args],
        cwd=str(REPO),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


def _wait_or_stop(proc: subprocess.Popen, wait_s: float, timeout: float = 15.0) -> str:
    try:
        proc.wait(timeout=wait_s)
    except subprocess.TimeoutExpired:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    return proc.stdout.read() if proc.stdout else ""


@pytest.mark.skipif(
    not (REPO / "tools" / "speedtest" / "rx.py").exists(),
    reason="legacy tree removed (M6)",
)
def test_new_tx_to_legacy_rx_interop(tmp_path):
    rx = _legacy_rx(12501)
    time.sleep(1.0)
    tx = _new_cli([
        "speedtest", "tx", "--peer", "127.0.0.1:12501", "--bind", "127.0.0.1",
        "--mode", "monitor", "--rate", "6", "--duration", "3",
        "--result-dir", str(tmp_path),
    ])
    tx_out = _wait_or_stop(tx, wait_s=10)
    rx_out = _wait_or_stop(rx, wait_s=8)
    assert tx.returncode == 0, f"new tx failed:\n{tx_out}"
    assert "RX 127.0.0.1:12501" in tx_out, f"no telemetry back:\n{tx_out}"
    assert "loss 0.00" in tx_out
    assert "hasil tersimpan" in tx_out  # result writer finally closed
    result_files = list(tmp_path.glob("speedtest-*.json"))
    assert result_files, "no result file written"
    payload = json.loads(result_files[0].read_text(encoding="utf-8"))
    assert payload["tool"] == "speedtest" and payload["mode"] == "monitor"


@pytest.mark.skipif(
    not (REPO / "tools" / "speedtest" / "tx.py").exists(),
    reason="legacy tree removed (M6)",
)
def test_legacy_tx_to_new_rx_interop(tmp_path):
    rx = _new_cli([
        "speedtest", "rx", "--port", "12502", "--bind", "127.0.0.1",
        "--duration", "6",
    ])
    time.sleep(1.0)
    tx = _legacy_tx(12502)
    tx_out = _wait_or_stop(tx, wait_s=10)
    rx_out = _wait_or_stop(rx, wait_s=8)
    assert tx.returncode == 0, f"legacy tx failed:\n{tx_out}"
    assert rx.returncode == 0, f"new rx failed:\n{rx_out}"
    assert "loss kumulatif: 0.00" in rx_out, f"loss over legacy path:\n{rx_out}"


@pytest.mark.skipif(
    not (REPO / "tools" / "udp-test" / "udp-test.py").exists(),
    reason="legacy tree removed (M6)",
)
def test_udpcheck_interop_both_directions(tmp_path):
    # new send -> legacy recv
    legacy_recv = subprocess.Popen(
        [PY, str(REPO / "tools" / "udp-test" / "udp-test.py"), "--mode", "recv",
         "--bind", "127.0.0.1", "--port", "12503", "--seconds", "4"],
        cwd=str(REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    time.sleep(0.8)
    sender = _new_cli([
        "udpcheck", "send", "--dest", "127.0.0.1:12503", "--mbps", "4",
        "--seconds", "2", "--bind", "127.0.0.1",
    ])
    sender_out = _wait_or_stop(sender, wait_s=8)
    recv_out = _wait_or_stop(legacy_recv, wait_s=10)
    assert sender.returncode == 0, sender_out
    assert "loss=0.00%" in recv_out, recv_out

    # legacy send -> new recv (recv must bind before the connected sender
    # starts; connected UDP sockets get ICMP-refused errors on early sends)
    new_recv = _new_cli([
        "udpcheck", "recv", "--port", "12504", "--bind", "127.0.0.1",
        "--seconds", "6",
    ])
    time.sleep(0.8)
    legacy_send = subprocess.Popen(
        [PY, str(REPO / "tools" / "udp-test" / "udp-test.py"), "--mode", "send",
         "--peer", "127.0.0.1", "--port", "12504", "--mbps", "4", "--seconds", "2"],
        cwd=str(REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    send_out = _wait_or_stop(legacy_send, wait_s=8)
    recv2_out = _wait_or_stop(new_recv, wait_s=12)
    assert legacy_send.returncode == 0, send_out
    assert "loss=0.00%" in recv2_out, recv2_out


class TestDoctor:
    def _run(self, monkeypatch, **patches):
        import camstream.runtime.doctor as doctor

        for target, replacement in patches.items():
            monkeypatch.setattr(target, replacement)
        checks = doctor.run_checks("auto")
        stats = doctor.summary(checks)
        return checks, stats

    def test_healthy_host(self):
        from camstream.runtime.doctor import run_checks, summary

        checks = run_checks("auto")
        stats = summary(checks)
        ids = {c.id for c in checks}
        assert {"python", "engine", "ffmpeg", "gst-binding", "config", "cameras",
                "port"} <= ids
        assert stats["failed"] == 0, [(c.id, c.detail) for c in checks if c.state == "fail"]

    def test_missing_ffmpeg_is_fail_with_hint(self, monkeypatch):
        import camstream.runtime.doctor as doctor

        monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
        checks = doctor.run_checks("ffmpeg")
        ffmpeg = next(c for c in checks if c.id == "ffmpeg")
        assert ffmpeg.state == "fail"
        assert ffmpeg.hint and "apt install ffmpeg" in ffmpeg.hint
        assert doctor.summary(checks)["exit_code"] == min(125, doctor.summary(checks)["failed"])
        assert doctor.summary(checks)["failed"] >= 1

    def test_json_output_shape(self, capsys):
        from camstream.cli.doctor import cmd_doctor
        import argparse

        args = argparse.Namespace(engine="auto", config=None, json=True, debug=False)
        rc = cmd_doctor(args)
        payload = json.loads(capsys.readouterr().out)
        assert "checks" in payload and "summary" in payload
        assert payload["summary"]["exit_code"] == rc

    def test_nv_warning_on_non_jetson(self):
        from camstream.runtime.doctor import run_checks

        checks = run_checks("gst")
        nv = next(c for c in checks if c.id == "gst-nv")
        if not nv.detail.startswith("available"):
            assert nv.state == "warn"
            assert "untested on real Jetson" in nv.detail or (
                nv.hint and "JetPack" in nv.hint
            )
