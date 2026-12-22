"""M5: setup wizard, start/status/stop verbs, error discipline, dashboard."""

import json
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from camstream.cli import main
from camstream.cli.run import run_streaming
from camstream.config.loader import load_config, load_env_file

REPO = Path(__file__).resolve().parents[1]
PY = sys.executable


class FakeHandle:
    """Poll-scriptable handle with live stats for dashboard tests."""

    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.stopped = False
        self.started = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def status(self):
        if len(self.statuses) > 1:
            return self.statuses.pop(0)
        return self.statuses[0]

    def wait(self, timeout=None):
        return 0


def _running_status(frame=150):
    return {
        "state": "running",
        "processes": [
            {
                "name": "tx:t1",
                "state": "running",
                "exit_code": None,
                "stats": {"frame": frame, "fps": 30.0, "bitrate_kbps": 3000},
                "stderr_tail": [],
                "argv": [],
            }
        ],
    }


class TestSetupWizard:
    def test_yes_mode_writes_valid_config(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        cfg = tmp_path / "config" / "camera-stream.toml"
        rc = main([
            "setup", "--yes", "--role", "tx", "--sources", "test:t1",
            "--dest", "127.0.0.1", "--config", str(cfg),
        ])
        assert rc == 0
        assert cfg.exists()
        assert "role = \"tx\"" in cfg.read_text(encoding="utf-8")
        env = load_env_file(cfg.parent / "local.env")
        assert env["RX_HOST"] == "127.0.0.1"
        # the written config loads and defines the test source
        loaded, _ = load_config(str(cfg), apply_process_env=False)
        assert loaded["sources"]["t1"]["type"] == "test"
        assert loaded["tx"]["sources"] == ["t1"]

    def test_start_dry_run_accepts_wizard_config(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        cfg = tmp_path / "config" / "camera-stream.toml"
        main([
            "setup", "--yes", "--role", "tx", "--sources", "test:t1",
            "--dest", "127.0.0.1", "--config", str(cfg),
        ])
        rc = main(["start", "--dry-run", "--config", str(cfg)])
        assert rc == 0
        out = capsys.readouterr().out
        assert "camera-stream plan" in out and "t1" in out

    def test_existing_config_refused_without_yes(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        cfg = tmp_path / "config" / "camera-stream.toml"
        rc = main([
            "setup", "--yes", "--role", "tx", "--sources", "test:t1",
            "--dest", "127.0.0.1", "--config", str(cfg),
        ])
        assert rc == 0
        capsys.readouterr()
        rc = main([
            "setup", "--role", "tx", "--sources", "test:t1",
            "--config", str(cfg),  # no --yes, stdin is not a tty
        ])
        assert rc == 2
        err = capsys.readouterr().err
        assert "already exists" in err and "--yes" in err

    def test_local_env_preserved_without_force(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        cfg = tmp_path / "config" / "camera-stream.toml"
        env_path = cfg.parent / "local.env"
        env_path.parent.mkdir(parents=True)
        env_path.write_text("RX_HOST=192.168.99.99\n", encoding="utf-8")
        main([
            "setup", "--yes", "--role", "tx", "--sources", "test:t1",
            "--dest", "127.0.0.1", "--config", str(cfg),
        ])
        env = load_env_file(env_path)
        assert env["RX_HOST"] == "192.168.99.99"  # preserved, not clobbered


class TestStartStatusStop:
    @pytest.fixture
    def site(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        cfg = tmp_path / "config" / "camera-stream.toml"
        main([
            "setup", "--yes", "--role", "tx", "--sources", "test:t1",
            "--dest", "127.0.0.1", "--mode", "static",
            "--config", str(cfg),
        ])
        return cfg

    def test_start_streams_status_sees_stop_ends(self, site, tmp_path):
        proc = subprocess.Popen(
            [PY, "-m", "camstream", "start", "--config", str(site),
             "--no-ui", "--engine", "ffmpeg"],
            cwd=str(tmp_path),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        time.sleep(3.0)

        # status: local pidfile points at the running instance
        status = subprocess.run(
            [PY, "-m", "camstream", "status", "--config", str(site)],
            cwd=str(tmp_path), capture_output=True, text=True, timeout=30,
        )
        assert status.returncode == 0, status.stdout + status.stderr
        assert "tx: pid=" in status.stdout

        # stop: SIGINTs the pid; the run must end cleanly (exit 0)
        stop = subprocess.run(
            [PY, "-m", "camstream", "stop", "--config", str(site)],
            cwd=str(tmp_path), capture_output=True, text=True, timeout=30,
        )
        assert stop.returncode == 0, stop.stdout + stop.stderr
        assert "stopped (pid" in stop.stdout
        tx_out = _wait(proc, 20)
        assert proc.returncode == 0, f"start did not exit cleanly:\n{tx_out}"
        assert not (site.parent / "run" / "tx.json").exists() or not _alive(
            site.parent / "run" / "tx.json"
        )

    def test_start_without_role_is_actionable(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "config").mkdir()
        (tmp_path / "config" / "camera-stream.toml").write_text(
            '[sources.t1]\ntype = "test"\n', encoding="utf-8"
        )
        rc = main(["start", "--config", str(tmp_path / "config" / "camera-stream.toml")])
        assert rc == 2  # error handler prints the setup hint


class TestRemoteStatusStop:
    def test_viewer_status_and_remote_stop(self, tmp_path):
        cfg = tmp_path / "config" / "camera-stream.toml"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(
            '[ports]\nmedia_base = 12390\ncontrol = 12396\n'
            '[tx]\nmode = "interactive"\nsources = ["t1"]\n'
            '[sources.t1]\ntype = "test"\n',
            encoding="utf-8",
        )
        tx = subprocess.Popen(
            [PY, "-m", "camstream", "tx", "--engine", "gst",
             "--fake-sources", "t1", "--dest", "127.0.0.1",
             "--config", str(cfg), "--no-ui"],
            cwd=str(tmp_path),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        time.sleep(2.5)
        try:
            status = subprocess.run(
                [PY, "-m", "camstream", "status", "--tx-host", "127.0.0.1",
                 "--control-port", "12396", "--config", str(cfg)],
                cwd=str(tmp_path), capture_output=True, text=True, timeout=30,
            )
            assert status.returncode == 0, status.stdout + status.stderr
            assert "state=streaming" in status.stdout or "state=idle" in status.stdout
            assert "t1" in status.stdout

            stop = subprocess.run(
                [PY, "-m", "camstream", "stop", "--tx-host", "127.0.0.1",
                 "--control-port", "12396", "--config", str(cfg)],
                cwd=str(tmp_path), capture_output=True, text=True, timeout=30,
            )
            assert stop.returncode == 0, stop.stdout + stop.stderr
            assert "state=idle" in stop.stdout
        finally:
            _wait(tx, 15)


class TestErrorDiscipline:
    def test_bad_config_no_traceback(self, tmp_path, capsys):
        bad = tmp_path / "bad.toml"
        bad.write_text("not [ valid toml", encoding="utf-8")
        rc = main(["tx", "--dry-run", "--config", str(bad)])
        captured = capsys.readouterr()
        assert rc == 2
        assert "camstream: error" in captured.err
        assert "Traceback" not in captured.err

    def test_missing_config_hints_example(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        rc = main(["tx", "--dry-run"])
        captured = capsys.readouterr()
        assert rc == 2
        assert "camera-stream.toml.example" in captured.err


class TestDashboard:
    def test_plain_dashboard_prints_rows_without_ansi(self, capsys):
        running = _running_status()
        exited = _running_status()
        exited["processes"][0]["state"] = "exited"
        exited["processes"][0]["exit_code"] = 0
        handle = FakeHandle([running, exited])
        rc = run_streaming("tx", handle, no_ui=True)
        assert rc == 0 and handle.stopped
        out = capsys.readouterr().out
        assert "\x1b[" not in out  # no ANSI codes anywhere
        assert "frame=150" in out  # plain rows carry identical information

    def test_rich_table_on_tty_like_stream(self, capsys):
        pytest.importorskip("rich")
        from camstream.ui.dashboard import dashboard_enabled, make_dashboard
        import io

        tty_like = io.StringIO()
        tty_like.isatty = lambda: True
        assert dashboard_enabled(no_ui=False, stream=tty_like)
        dash = make_dashboard("tx", ["source", "state"], no_ui=False, stream=tty_like)
        assert type(dash).__name__ == "TableDashboard"
        with dash:
            dash.render([["tx:t1", "running", 10, 30.0, 3000]])
        assert "tx:t1" in tty_like.getvalue()


def _wait(proc: subprocess.Popen, timeout: float) -> str:
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    return proc.stdout.read() if proc.stdout else ""


def _alive(state_file: Path) -> bool:
    try:
        payload = json.loads(state_file.read_text(encoding="utf-8"))
        pid = payload["pid"]
        import os

        os.kill(pid, 0)
        return True
    except (OSError, ValueError, KeyError):
        return False
