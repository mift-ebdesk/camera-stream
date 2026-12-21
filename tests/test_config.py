"""Config loader tests: precedence, validation errors, credentials."""

import pytest

from camstream.config.loader import (
    DEFAULTS,
    ConfigError,
    deep_merge,
    load_config,
    load_env_file,
    resolve_credential,
)


def _write(path, text):
    path.write_text(text, encoding="utf-8")
    return str(path)


class TestPrecedence:
    def test_defaults_when_file_empty(self, tmp_path):
        cfg_path = _write(tmp_path / "c.toml", "")
        cfg, path = load_config(cfg_path, apply_process_env=False)
        assert path.name == "c.toml"
        assert cfg["link"]["max_mbps"] == DEFAULTS["link"]["max_mbps"]
        assert cfg["ports"]["media_base"] == 1234

    def test_file_overrides_defaults(self, tmp_path):
        cfg_path = _write(tmp_path / "c.toml", '[link]\nmax_mbps = 12\n')
        cfg, _ = load_config(cfg_path, apply_process_env=False)
        assert cfg["link"]["max_mbps"] == 12
        assert cfg["ports"]["control"] == 1236  # untouched default

    def test_env_overrides_file(self, tmp_path):
        cfg_path = _write(tmp_path / "c.toml", '[link]\nmax_mbps = 12\n')
        cfg, _ = load_config(
            cfg_path,
            env_overrides={"CAMSTREAM_MAX_MBPS": "8"},
            apply_process_env=False,
        )
        assert cfg["link"]["max_mbps"] == 8

    def test_env_string_keys(self, tmp_path):
        cfg_path = _write(tmp_path / "c.toml", "")
        cfg, _ = load_config(
            cfg_path,
            env_overrides={
                "CAMSTREAM_ROLE": "rx",
                "CAMSTREAM_RECORD_DIR": "/tmp/rec",
            },
            apply_process_env=False,
        )
        assert cfg["role"] == "rx"
        assert cfg["rx"]["record_dir"] == "/tmp/rec"

    def test_deep_merge_replaces_lists(self):
        merged = deep_merge({"a": {"list": [1, 2]}}, {"a": {"list": [9]}})
        assert merged["a"]["list"] == [9]


class TestValidation:
    def test_bad_role(self, tmp_path):
        cfg_path = _write(tmp_path / "c.toml", 'role = "server"\n')
        with pytest.raises(ConfigError, match="role must be one of"):
            load_config(cfg_path, apply_process_env=False)

    def test_bad_toml(self, tmp_path):
        cfg_path = _write(tmp_path / "c.toml", "this is not [ valid toml")
        with pytest.raises(ConfigError, match="invalid TOML"):
            load_config(cfg_path, apply_process_env=False)

    def test_unknown_source_type(self, tmp_path):
        cfg_path = _write(
            tmp_path / "c.toml",
            '[sources.x]\ntype = "webcam"\n',
        )
        with pytest.raises(ConfigError, match="type must be one of"):
            load_config(cfg_path, apply_process_env=False)

    def test_rtp_source_requires_address_and_port(self, tmp_path):
        cfg_path = _write(tmp_path / "c.toml", '[sources.go2]\ntype = "rtp"\n')
        with pytest.raises(ConfigError, match="needs address and port"):
            load_config(cfg_path, apply_process_env=False)

    def test_tx_sources_reference_must_exist(self, tmp_path):
        cfg_path = _write(
            tmp_path / "c.toml",
            '[tx]\nsources = ["ghost"]\n[sources.real]\ntype = "test"\n',
        )
        with pytest.raises(ConfigError, match=r"\[sources\.ghost\]"):
            load_config(cfg_path, apply_process_env=False)

    def test_env_int_must_be_int(self, tmp_path):
        cfg_path = _write(tmp_path / "c.toml", "")
        with pytest.raises(ConfigError, match="must be an integer"):
            load_config(
                cfg_path,
                env_overrides={"CAMSTREAM_MEDIA_BASE": "abc"},
                apply_process_env=False,
            )


class TestEnvFile:
    def test_parse_and_quotes(self, tmp_path):
        env_path = tmp_path / "local.env"
        env_path.write_text(
            "# comment\n\nTX_HOST=192.168.1.10\n"
            'RX_HOST="192.168.1.50"\n'
            "BROKEN LINE NO EQUALS\n"
            "  SPACED =  value  \n",
            encoding="utf-8",
        )
        values = load_env_file(env_path)
        assert values == {
            "TX_HOST": "192.168.1.10",
            "RX_HOST": "192.168.1.50",
            "SPACED": "value",
        }

    def test_missing_file_is_empty(self, tmp_path):
        assert load_env_file(tmp_path / "nope.env") == {}


class TestCredentials:
    def test_literal_wins(self):
        value, note = resolve_credential("10.1.1.1", {"RX_HOST": "192.168.0.9"})
        assert value == "10.1.1.1" and note is None

    def test_key_resolves(self):
        value, note = resolve_credential("RX_HOST", {"RX_HOST": "192.168.0.9"})
        assert value == "192.168.0.9" and note == "RX_HOST"

    def test_default_key_fallback(self):
        value, note = resolve_credential(None, {"RX_HOST": "192.168.0.9"}, "RX_HOST")
        assert value == "192.168.0.9" and note == "RX_HOST"

    def test_unresolvable(self):
        value, note = resolve_credential(None, {}, "RX_HOST")
        assert value is None and note is None
