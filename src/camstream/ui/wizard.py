"""Setup wizard — a config writer, nothing more (P8).

Prompts (interactive) or flags (``--yes`` with zero prompts) collect:
role, sources, destination, link budget, mode — then render
``camera-stream.toml`` + merge ``local.env`` and run a short UDP probe.

Rules: existing ``local.env`` values are never overwritten without
``--force``; an existing config file needs ``--yes``/``--force`` to be
replaced; non-interactive stdin without ``--yes`` fails with a hint.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from camstream.cameras import enumerate_cameras
from camstream.config.loader import load_env_file
from camstream.spec import parse_source_token

ROLES = ("tx", "rx", "relay")
DEFAULT_PROBE_SECONDS = 3.0


# ---------------------------------------------------------------------------
# prompt helpers (all have flag equivalents)
# ---------------------------------------------------------------------------


def _prompt_choice(title: str, options: list[str], default: str | None = None) -> str:
    print(title)
    for index, option in enumerate(options, 1):
        print(f"  {index}) {option}")
    suffix = f" [{default}]" if default else ""
    raw = input(f"choose{suffix}: ").strip()
    if not raw and default:
        return default
    if raw.isdigit() and 1 <= int(raw) <= len(options):
        return options[int(raw) - 1]
    if raw in options:
        return raw
    print(f"  invalid choice: {raw!r}", file=sys.stderr)
    return _prompt_choice(title, options, default)


def _prompt_value(title: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    raw = input(f"{title}{suffix}: ").strip()
    return raw or (default or "")


# ---------------------------------------------------------------------------
# config rendering
# ---------------------------------------------------------------------------


def render_config_toml(
    role: str,
    source_tokens: list[str],
    max_mbps: float,
    mode: str,
    media_base: int,
    control_port: int,
    dest_key: str | None = None,
) -> str:
    """Render a minimal valid TOML from wizard answers.

    Source tokens reuse the CLI ad-hoc grammar (one shared parser):
    ``test:NAME`` · ``v4l2:DEVICE`` · ``rtp:ADDR[:PORT][@IFACE]`` ·
    ``[name=]rtp:ADDR[:PORT]`` · or a plain camera profile name (-> v4l2
    camera=X, id slugified). Ids are slugified and deduplicated so the
    rendered TOML is always parseable.
    ``dest_key`` (RX_HOST/TX_HOST) becomes the configured destinations so a
    flag-less `camstream start` streams to the wizard's peer.
    """
    source_blocks: list[str] = []
    declared: list[str] = []
    seen: set[str] = set()
    for token in source_tokens:
        token = token.strip()
        if not token:
            continue
        spec = parse_source_token(token, plain_as_camera=True)
        sid = spec.id
        counter = 2
        while sid in seen:
            sid = f"{sid}-{counter}"
            counter += 1
        seen.add(sid)
        spec.id = sid
        declared.append(sid)

        block = [f"[sources.{sid}]", f'type = "{spec.type}"']
        if spec.type == "v4l2":
            if spec.camera:
                block.append(f'camera = "{spec.camera}"')
            if spec.device:
                block.append(f'device = "{spec.device}"')
        elif spec.type == "rtp":
            block.append(f'address = "{spec.address}"')
            if spec.port:
                block.append(f"port = {spec.port}")
            if spec.iface:
                block.append(f'iface = "{spec.iface}"')
        source_blocks.append("\n".join(block) + "\n")

    destinations_line = ""
    if dest_key:
        destinations_line = f'destinations = ["{dest_key}"]\n'

    tx_block = (
        f"[tx]\n"
        f'mode = "{mode}"\n'
        f"sources = [" + ", ".join(f'"{sid}"' for sid in declared) + "]\n"
        + (destinations_line if role == "tx" else "")
    )
    relay_block = destinations_line if role == "relay" else ""

    lines = [
        f'role = "{role}"',
        "",
        "[link]",
        f"max_mbps = {int(max_mbps)}",
        "",
        "[ports]",
        f"media_base = {int(media_base)}",
        f"control = {int(control_port)}",
        "",
        tx_block,
        *source_blocks,
        "[rx]",
        'record_dir = "record"',
    ]
    if relay_block:
        lines += ["[relay]", relay_block.rstrip()]
    text = "\n".join(lines) + "\n"

    # W6b: never write TOML that we cannot parse back — validate first
    from camstream.config.loader import validate_toml_text

    validate_toml_text(text)
    return text


# ---------------------------------------------------------------------------
# the wizard
# ---------------------------------------------------------------------------


def run_setup(args: Any) -> int:
    from camstream.cli.verbs import _verbs_error

    config_path = (
        Path(args.config).expanduser()
        if args.config
        else Path.cwd() / "config" / "camera-stream.toml"
    )
    env_path = config_path.parent / "local.env"
    interactive = sys.stdin.isatty() and not args.yes

    # ---- answers ---------------------------------------------------------
    role = getattr(args, "role", None)
    if role:
        if role not in ROLES:
            _verbs_error(f"--role must be one of {', '.join(ROLES)}")
            return 2
    elif interactive:
        role = _prompt_choice("Device role?", list(ROLES), "tx")
    else:
        _verbs_error(
            "setup needs --role (or run interactively in a terminal); "
            "non-interactive runs use --yes with flags only"
        )
        return 2

    source_tokens: list[str] = []
    raw_sources = getattr(args, "sources", None)
    if raw_sources:
        source_tokens = [t.strip() for chunk in raw_sources for t in chunk.split(",") if t.strip()]
    elif interactive and role == "tx":
        cameras = enumerate_cameras()
        options = ["test:t1"] + [cam.id for cam in cameras]
        print("Default sources to stream (multi-select with commas, e.g. 1,2):")
        for index, option in enumerate(options, 1):
            print(f"  {index}) {option}")
        raw = input("choose [1]: ").strip() or "1"
        picked: list[str] = []
        for part in raw.split(","):
            part = part.strip()
            if part.isdigit() and 1 <= int(part) <= len(options):
                picked.append(options[int(part) - 1])
            elif part:
                picked.append(part)
        from camstream.spec import slugify

        source_tokens = [slugify(t) for t in picked]
    elif role == "tx":
        _verbs_error(
            "setup needs --sources for a tx role in non-interactive mode "
            "(ad-hoc forms: test:t1, v4l2:DEVICE, rtp:ADDR[:PORT], or a camera name)"
        )
        return 2

    dest = getattr(args, "dest", None)
    if dest is None and interactive and role in ("tx", "relay"):
        dest = _prompt_value("IP laptop GCS (tujuan)", "127.0.0.1")
    elif dest is None and interactive and role == "rx":
        dest = _prompt_value("IP robot (sumber TX)", "127.0.0.1")

    max_mbps = getattr(args, "max_mbps", None)
    if max_mbps is None:
        max_mbps = 24
        if interactive:
            try:
                max_mbps = float(_prompt_value("Budget link Mbps", "24"))
            except ValueError:
                max_mbps = 24

    mode = getattr(args, "mode", None)
    if mode not in ("interactive", "static"):
        mode = "static" if interactive and role == "tx" else "interactive"
        if interactive:
            mode = _prompt_choice("Mode TX?", ["interactive", "static"], mode)

    # ---- guards ------------------------------------------------------------
    existing_env = load_env_file(env_path)
    if config_path.exists() and not (args.yes or args.force):
        if not interactive:
            _verbs_error(
                f"{config_path} already exists — pass --yes (or --force) to "
                f"overwrite, or choose another --config path"
            )
            return 2
        answer = input(f"{config_path} already exists. Overwrite? [y/N]: ").strip().lower()
        if answer not in ("y", "yes"):
            print("setup cancelled")
            return 1

    # ---- write config --------------------------------------------------------
    media_base = getattr(args, "port", None) or 1234
    control_port = getattr(args, "control_port", None) or 1236
    dest_key = "RX_HOST" if role in ("tx", "relay") else "TX_HOST"
    toml_text = render_config_toml(
        role,
        source_tokens,
        max_mbps,
        mode,
        media_base,
        control_port,
        dest_key if dest else None,
    )
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(toml_text, encoding="utf-8")
    print(f"writing {config_path} ... ok")

    # ---- merge local.env (never clobber existing values without --force) ------
    env_updates: dict[str, str] = {}
    if dest:
        if dest_key in existing_env and not args.force:
            print(
                f"local.env: {dest_key} already exists ({existing_env[dest_key]}) — "
                f"kept (use --force to overwrite)"
            )
        else:
            env_updates[dest_key] = dest
    if env_updates or not env_path.exists():
        lines = [
            f"{key}={value}"
            for key, value in {**existing_env, **env_updates}.items()
        ]
        env_path.write_text(
            "# camera-stream local credentials (git-ignored)\n" + "\n".join(lines) + "\n",
            encoding="utf-8",
        )
        print(f"writing {env_path} ... ok" + (
            f" ({', '.join(env_updates)})" if env_updates else ""
        ))

    # ---- link probe -------------------------------------------------------------
    probe_dest = env_updates.get(dest_key) or existing_env.get(dest_key)
    if probe_dest:
        print(f"link probe (udpcheck, {DEFAULT_PROBE_SECONDS:.0f} s) ...")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "camstream",
                "udpcheck",
                "send",
                "--dest",
                probe_dest,
                "--port",
                str(media_base),
                "--mbps",
                "1",
                "--seconds",
                str(DEFAULT_PROBE_SECONDS),
            ],
            capture_output=True,
            text=True,
        )
        tail = (result.stdout or result.stderr or "").strip().splitlines()
        print("  " + (tail[-1] if tail else "(no output)"))

    # ---- daily-use commands -------------------------------------------------------
    print("\nDone. Daily commands:")
    print("  camstream start")
    print("  camstream status")
    print("  camstream stop")
    return 0
