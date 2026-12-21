"""Spec builder tests: source selection, port map, destinations, dry-run plan."""

import argparse
import json
from pathlib import Path

import pytest

from camstream.config.loader import CamStreamEnv, ConfigError, load_config
from camstream.engines.base import detect_engine
from camstream.spec import (
    build_relay_spec,
    build_rx_spec,
    build_tx_spec,
    format_tx_plan,
    parse_adhoc_source,
)

CAMERA_JSON = {
    "schema_version": 1,
    "device": {"linux": "/dev/video0"},
    "default_profile": "hd",
    "profiles": {
        "lr": {
            "capture": {"width": 640, "height": 480},
            "output": {"width": 640, "height": 360},
            "fps": 30,
            "bitrate_kbps": 1000,
        },
        "hd": {
            "capture": {"width": 1280, "height": 720},
            "output": {"width": 1280, "height": 720},
            "fps": 30,
            "bitrate_kbps": 3000,
        },
        "max": {
            "capture": {"width": 1920, "height": 1080},
            "output": {"width": 1920, "height": 1080},
            "fps": 30,
            "bitrate_kbps": 8000,
        },
    },
}

SITE_TOML = """
[link]
max_mbps = 10

[ports]
media_base = 5000
control = 6000

[tx]
mode = "interactive"
sources = ["thermal", "go2"]

[sources.thermal]
type = "v4l2"
camera = "thermal"

[sources.go2]
type = "rtp"
address = "230.1.1.1"
port = 1720

[sources.t1]
type = "test"
"""


def _tx_args(**overrides):
    base = dict(
        source=None,
        all=False,
        camera=None,
        list_sources=False,
        fake_sources=None,
        no_control=False,
        idle_timeout=None,
        control_port=None,
        token=None,
        token_env=None,
        dest=["127.0.0.1"],
        broadcast=False,
        broadcast_address=None,
        profile=None,
        bitrate=None,
        gop=None,
        encoder=None,
        port=None,
        source_port=None,
        print_port_map=False,
        preview=False,
        engine="auto",
        config=None,
        dry_run=True,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config" / "cameras").mkdir(parents=True)
    (tmp_path / "config" / "cameras" / "thermal.json").write_text(
        json.dumps(CAMERA_JSON), encoding="utf-8"
    )
    (tmp_path / "config" / "camera-stream.toml").write_text(SITE_TOML, encoding="utf-8")
    cfg, path = load_config(None, apply_process_env=False)
    return cfg, path, CamStreamEnv(tmp_path / "config"), tmp_path / "config" / "cameras"


class TestAdhocParsing:
    def test_v4l2(self):
        spec = parse_adhoc_source("v4l2:/dev/video0")
        assert spec.type == "v4l2" and spec.id == "video0" and spec.device == "/dev/video0"

    def test_rtp_with_port(self):
        spec = parse_adhoc_source("rtp:230.1.1.1:1720")
        assert spec.type == "rtp" and spec.address == "230.1.1.1" and spec.port == 1720

    def test_rtp_default_port(self):
        assert parse_adhoc_source("rtp:230.1.1.1").port == 1720

    def test_test_source(self):
        assert parse_adhoc_source("test:t1").id == "t1"

    def test_invalid(self):
        with pytest.raises(ConfigError, match="ad-hoc"):
            parse_adhoc_source("webcam:1")
        with pytest.raises(ConfigError, match="not a config id"):
            parse_adhoc_source("plainname")


class TestBuildTx:
    def test_config_default_selection_and_port_map(self, site):
        cfg, path, env, cameras = site
        spec = build_tx_spec(_tx_args(engine="ffmpeg"), cfg, env, cameras, path)
        assert [s.id for s in spec.sources] == ["thermal", "go2"]
        assert spec.port_map == {"go2": 5000, "thermal": 5001}
        assert spec.engine == "ffmpeg" and spec.mode == "interactive"
        assert spec.control_port == 6000

    def test_explicit_adhoc_overrides_default(self, site):
        cfg, path, env, cameras = site
        spec = build_tx_spec(
            _tx_args(source=["test:t1"], engine="ffmpeg"), cfg, env, cameras, path
        )
        assert [s.id for s in spec.sources] == ["t1"]
        assert spec.port_map == {"t1": 5000}

    def test_v4l2_profile_resolution_and_guard(self, site):
        cfg, path, env, cameras = site
        spec = build_tx_spec(
            _tx_args(source=["thermal"], dest=["127.0.0.1"], engine="ffmpeg"),
            cfg,
            env,
            cameras,
            path,
        )
        resolved = spec.resolved_profiles["thermal"]
        assert resolved.name == "hd" and resolved.bitrate_kbps == 3000
        assert spec.guard_ok and "3.0 Mbps" in spec.guard_message

    def test_profile_max_requires_camera_json(self, tmp_path):
        cfg, path = load_config(_minimal_toml(tmp_path), apply_process_env=False)
        args = _tx_args(source=["v4l2:/dev/video0"], profile="max", engine="ffmpeg")
        with pytest.raises(ConfigError, match="needs a camera profile"):
            build_tx_spec(args, cfg, CamStreamEnv(tmp_path), tmp_path, path)

    def test_builtin_lr_without_camera_json(self, tmp_path):
        cfg, path = load_config(_minimal_toml(tmp_path), apply_process_env=False)
        args = _tx_args(source=["v4l2:/dev/video0"], profile="lr", engine="ffmpeg")
        spec = build_tx_spec(args, cfg, CamStreamEnv(tmp_path), tmp_path, path)
        assert spec.resolved_profiles["video0"].bitrate_kbps == 1000

    def test_fake_sources_marked(self, site):
        cfg, path, env, cameras = site
        spec = build_tx_spec(
            _tx_args(source=["thermal", "go2"], fake_sources=["go2"], engine="ffmpeg"),
            cfg,
            env,
            cameras,
            path,
        )
        by_id = {s.id: s for s in spec.sources}
        assert by_id["thermal"].fake is False
        assert by_id["go2"].fake is True

    def test_unknown_fake_source(self, site):
        cfg, path, env, cameras = site
        with pytest.raises(ConfigError, match="fake-sources names unknown"):
            build_tx_spec(
                _tx_args(source=["go2"], fake_sources=["nope"], engine="ffmpeg"),
                cfg,
                env,
                cameras,
                path,
            )

    def test_dest_and_broadcast_exclusive(self, site):
        cfg, path, env, cameras = site
        with pytest.raises(ConfigError, match="cannot be combined"):
            build_tx_spec(
                _tx_args(broadcast=True, engine="ffmpeg"), cfg, env, cameras, path
            )

    def test_dest_credential_resolution(self, site):
        cfg, path, env, cameras = site
        env.values["RX_HOST"] = "192.168.1.50"
        spec = build_tx_spec(
            _tx_args(dest=["RX_HOST:9999"], engine="ffmpeg"), cfg, env, cameras, path
        )
        dest = spec.destinations[0]
        assert dest.ip == "192.168.1.50" and dest.port == 9999
        assert dest.source_note == "RX_HOST"

    def test_no_destination_hints_rx_host(self, site):
        cfg, path, env, cameras = site
        with pytest.raises(ConfigError, match="RX_HOST"):
            build_tx_spec(_tx_args(dest=[], engine="ffmpeg"), cfg, env, cameras, path)

    def test_port_override_and_collision(self, site):
        cfg, path, env, cameras = site
        spec = build_tx_spec(
            _tx_args(source_port=["thermal=6001"], engine="ffmpeg"),
            cfg,
            env,
            cameras,
            path,
        )
        assert spec.port_map == {"go2": 5000, "thermal": 6001}
        with pytest.raises(ConfigError, match="collision"):
            build_tx_spec(
                _tx_args(source_port=["thermal=5000"], engine="ffmpeg"),
                cfg,
                env,
                cameras,
                path,
            )

    def test_static_mode_flag(self, site):
        cfg, path, env, cameras = site
        spec = build_tx_spec(_tx_args(no_control=True, engine="ffmpeg"), cfg, env, cameras, path)
        assert spec.mode == "static"

    def test_auto_engine_wiring(self, site):
        cfg, path, env, cameras = site
        spec = build_tx_spec(_tx_args(), cfg, env, cameras, path)
        assert spec.engine == detect_engine("auto")

    def test_plan_contains_port_map(self, site):
        cfg, path, env, cameras = site
        spec = build_tx_spec(_tx_args(engine="ffmpeg"), cfg, env, cameras, path)
        plan = format_tx_plan(spec)
        assert "camera-stream plan" in plan
        assert "go2=5000" in plan and "thermal=5001" in plan


class TestBuildRx:
    def test_listen_requires_sources(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        _minimal_toml(tmp_path)
        cfg, path = load_config(None, apply_process_env=False)
        args = argparse.Namespace(
            listen=True, source=None, port=None, source_port=None,
            control_port=None, token=None, token_env=None, tx_host=None,
            bind=None, headless=False, record=None, record_dir=None,
            engine="ffmpeg", config=None, dry_run=True,
        )
        with pytest.raises(ConfigError, match="--listen needs"):
            build_rx_spec(args, cfg, CamStreamEnv(tmp_path), path)

    def test_listen_port_map(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        _minimal_toml(tmp_path)
        cfg, path = load_config(None, apply_process_env=False)
        args = argparse.Namespace(
            listen=True, source=["a", "b"], port=7000, source_port=None,
            control_port=None, token=None, token_env=None, tx_host=None,
            bind=None, headless=True, record="rec.mp4", record_dir=None,
            engine="ffmpeg", config=None, dry_run=True,
        )
        spec = build_rx_spec(args, cfg, CamStreamEnv(tmp_path), path)
        assert spec.port_map == {"a": 7000, "b": 7001}
        assert spec.mode == "listen" and spec.headless

    def test_interactive_requires_tx_host(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        _minimal_toml(tmp_path)
        cfg, path = load_config(None, apply_process_env=False)
        args = argparse.Namespace(
            listen=False, source=None, port=None, source_port=None,
            control_port=None, token=None, token_env=None, tx_host=None,
            bind=None, headless=False, record=None, record_dir=None,
            engine="ffmpeg", config=None, dry_run=True,
        )
        with pytest.raises(ConfigError, match="TX_HOST"):
            build_rx_spec(args, cfg, CamStreamEnv(tmp_path), path)


class TestBuildRelay:
    def _relay_args(self, **over):
        base = dict(
            source="127.0.0.1:1234",
            dest=["127.0.0.1:4321"],
            broadcast=False,
            broadcast_address=None,
            bind=None,
            port=None,
            preview=None,
            engine="auto",
            config=None,
            dry_run=True,
        )
        base.update(over)
        return argparse.Namespace(**base)

    def test_ok(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        _minimal_toml(tmp_path)
        cfg, path = load_config(None, apply_process_env=False)
        spec = build_relay_spec(self._relay_args(), cfg, CamStreamEnv(tmp_path), path)
        assert spec.source_ip == "127.0.0.1" and spec.listen_port == 1234
        assert spec.destinations[0].ip == "127.0.0.1"

    def test_public_destination_rejected(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        _minimal_toml(tmp_path)
        cfg, path = load_config(None, apply_process_env=False)
        with pytest.raises(ConfigError, match="private or loopback"):
            build_relay_spec(
                self._relay_args(dest=["8.8.8.8"]), cfg, CamStreamEnv(tmp_path), path
            )

    def test_no_destination(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        _minimal_toml(tmp_path)
        cfg, path = load_config(None, apply_process_env=False)
        with pytest.raises(ConfigError, match="needs destinations"):
            build_relay_spec(self._relay_args(dest=[]), cfg, CamStreamEnv(tmp_path), path)


def _minimal_toml(tmp_path: Path) -> str:
    toml = tmp_path / "config" / "camera-stream.toml"
    toml.parent.mkdir(parents=True, exist_ok=True)
    toml.write_text(
        '[ports]\nmedia_base = 5000\n[tx]\nsources = []\n[sources.t1]\ntype = "test"\n',
        encoding="utf-8",
    )
    return str(toml)
