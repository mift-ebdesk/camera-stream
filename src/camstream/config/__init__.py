"""Configuration layer: defaults + TOML file + CAMSTREAM_* env + local.env.

Precedence (P5): CLI flag > environment > config file > built-in default.

Site files live in ``<repo>/config/`` (see docs/CONFIG.md):
``camera-stream.toml`` (committed defaults), ``cameras/*.json`` (generated
profiles), ``local.env`` (git-ignored secrets and site IPs).
"""

from __future__ import annotations

from .loader import (
    DEFAULTS,
    CamStreamEnv,
    ConfigError,
    load_config,
    load_env_file,
    parse_toml_text,
    resolve_credential,
    validate_toml_text,
)

__all__ = [
    "DEFAULTS",
    "CamStreamEnv",
    "ConfigError",
    "load_config",
    "load_env_file",
    "parse_toml_text",
    "resolve_credential",
    "validate_toml_text",
]
