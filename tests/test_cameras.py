"""Camera registry tests with fake runners (no hardware needed)."""

import json

import pytest

from camstream.cameras import enumerate_cameras, generate_profile, probe_device
from camstream.cameras.profile import (
    BUILTIN_PROFILES,
    load_camera_profile,
    resolve_profile,
)
from camstream.config.loader import ConfigError

LIST_DEVICES_OUT = """\
USB Camera (em2880):
	/dev/video0
	/dev/video1

HD Camera (usb-0000:00:14.0-2):
	/dev/video2
"""

LIST_FORMATS_OUT = """\
ioctl: VIDIOC_ENUM_FMT
	Type: Video Capture

	Pixel Format      : 'YUYV'
	Name              : YUYV 4:2:2
		Size: Discrete 640x480
			Interval: Discrete 0.033s (30.000 fps)
			Interval: Discrete 0.040s (25.000 fps)
		Size: Discrete 1280x720
			Interval: Discrete 0.033s (30.000 fps)
	Pixel Format      : 'MJPG'
	Name              : MJPEG
		Size: Discrete 1280x720
			Interval: Discrete 0.016s (60.000 fps)
"""


def fake_runner(responses):
    def runner(argv):
        for needle, (rc, out, err) in responses.items():
            if needle in " ".join(argv):
                return rc, out, err
        raise AssertionError(f"unexpected command: {argv}")

    return runner


class TestEnumerate:
    def test_linux_v4l2ctl(self):
        runner = fake_runner({"--list-devices": (0, LIST_DEVICES_OUT, "")})
        cameras = enumerate_cameras(runner)
        assert [(c.id, c.device) for c in cameras] == [
            ("USB Camera (em2880)", "/dev/video0"),
            ("HD Camera (usb-0000:00:14.0-2)", "/dev/video2"),
        ]
        assert all(c.os == "linux" for c in cameras)

    def test_failure_falls_back_to_empty(self, monkeypatch):
        # v4l2-ctl "available" via injected runner but fails; no /dev fallback devices
        monkeypatch.setattr("camstream.cameras.probe._video_devices", lambda: [])
        runner = fake_runner({"--list-devices": (1, "", "error")})
        assert enumerate_cameras(runner) == []


class TestProbe:
    def test_v4l2_formats_ext(self):
        runner = fake_runner({"--list-formats-ext": (0, LIST_FORMATS_OUT, "")})
        modes = probe_device("/dev/video0", runner)
        # sorted by area desc; 1280x720 max fps across formats = 60 (MJPG)
        assert modes[0].width == 1280 and modes[0].height == 720 and modes[0].fps == 60.0
        assert any(m.width == 640 and m.height == 480 and m.fps == 30.0 for m in modes)


class TestGenerateProfile:
    def test_schema_v1_written(self, tmp_path):
        modes = [
            {"width": 1280, "height": 720, "fps": 60.0},
            {"width": 640, "height": 480, "fps": 30.0},
        ]
        out = tmp_path / "cameras" / "cam0.json"
        profile = generate_profile("cam0", {"linux": "/dev/video0"}, modes, out)
        assert profile["schema_version"] == 1
        assert profile["default_profile"] == "hd"
        assert profile["device"] == {"linux": "/dev/video0"}
        assert profile["profiles"]["max"]["capture"] == {"width": 1280, "height": 720}
        assert profile["profiles"]["max"]["fps"] == 60
        # estimate: w*h*fps*0.1/1000
        assert profile["profiles"]["max"]["bitrate_kbps"] == int(
            round(1280 * 720 * 60 * 0.1 / 1000)
        )
        assert json.loads(out.read_text(encoding="utf-8")) == profile

    def test_no_modes_is_actionable(self, tmp_path):
        with pytest.raises(ConfigError, match="no probed modes"):
            generate_profile("cam0", {}, [], tmp_path / "x.json")


class TestResolveProfile:
    def test_builtin_hd_by_default(self):
        resolved = resolve_profile(None, None)
        assert resolved.name == "hd" and resolved.bitrate_kbps == 3000
        assert resolved.gop == 30  # gop follows fps

    def test_builtin_max_requires_json(self):
        with pytest.raises(ConfigError, match="requires a camera profile"):
            resolve_profile(None, "max")

    def test_camera_default_profile(self, tmp_path):
        path = tmp_path / "cam.json"
        path.write_text(json.dumps({"schema_version": 1, "device": {},
                                    "default_profile": "lr",
                                    "profiles": {"lr": {"fps": 25, "bitrate_kbps": 1000,
                                                         "gop": 25}}}),
                        encoding="utf-8")
        profile = load_camera_profile(tmp_path, "cam")
        resolved = resolve_profile(profile, None, camera="cam")
        assert resolved.name == "lr" and resolved.fps == 25 and resolved.gop == 25
        assert resolved.origin == "camera:cam/lr"

    def test_overrides(self):
        resolved = resolve_profile(None, "hd", bitrate_override=2000, gop_override=0)
        assert resolved.bitrate_kbps == 2000
        assert resolved.gop == 30  # 0 = follow fps

    def test_builtins_are_contract_compliant(self):
        assert BUILTIN_PROFILES["lr"]["bitrate_kbps"] == 1000
        assert BUILTIN_PROFILES["hd"]["bitrate_kbps"] == 3000
