"""`camstream rx` — receive via control channel (interactive) or --listen."""

from __future__ import annotations

import argparse
import shlex
import sys
from pathlib import Path

from camstream.cameras import default_cameras_dir
from camstream.cli.run import run_streaming
from camstream.config.loader import CamStreamEnv, ConfigError, load_config
from camstream.control import ControlClient, ControlClientError, ControlRequestError
from camstream.engines import engine_for
from camstream.runtime.supervision import CompositeHandle
from camstream.spec import build_rx_spec, format_rx_plan


def _interactive_prompt(available: list[str]) -> list[str]:
    print("available sources on TX:")
    for index, sid in enumerate(available, 1):
        print(f"  {index}) {sid}")
    try:
        raw = input("select (numbers or ids, comma-separated, or 'all'): ").strip()
    except EOFError:
        raise ConfigError(
            "stdin is not interactive: pass --source ID[,ID] explicitly"
        ) from None
    if not raw or raw.lower() == "all":
        return list(available)
    chosen: list[str] = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        if token.isdigit() and 1 <= int(token) <= len(available):
            chosen.append(available[int(token) - 1])
        else:
            chosen.append(token)
    # dedupe, keep order
    seen: set[str] = set()
    return [c for c in chosen if not (c in seen or seen.add(c))]


def _record_path(spec, source_id: str) -> Path | None:
    if not spec.record_template:
        return None
    path = Path(spec.record_dir) / spec.record_template.replace("{source}", source_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _confirm_record_overwrite(spec, args) -> None:
    """Warn (or prompt on a TTY) when recordings would overwrite files."""
    if not spec.record_template:
        return
    candidates: list[Path] = []
    ids = spec.sources if spec.mode == "listen" else list(
        getattr(args, "source", None) or []
    )
    for source_id in ids or ["{source}"]:
        candidates.append(
            Path(spec.record_dir)
            / spec.record_template.replace("{source}", source_id)
        )
    existing = [p for p in candidates if p.exists()]
    if not existing:
        return
    if getattr(args, "yes", False) or not sys.stdin.isatty():
        print(
            f"rx: overwriting existing recording(s): "
            f"{', '.join(str(p) for p in existing)}"
        )
        return
    answer = input(
        f"overwrite existing recording(s) {existing}? [y/N]: "
    ).strip().lower()
    if answer not in ("y", "yes"):
        raise ConfigError(
            "recording declined; pass a different --record template or "
            "--record-dir"
        )


def cmd_rx(args: argparse.Namespace) -> int:
    cfg, config_path = load_config(args.config)
    env = CamStreamEnv()

    if args.list_sources:
        if args.listen:
            from camstream.cli.tx import _source_catalog

            print(_source_catalog(cfg, default_cameras_dir()))
            return 0
        spec = build_rx_spec(args, cfg, env, config_path)
        client = ControlClient(spec.tx_host, spec.control_port)
        try:
            ready = client.connect()
        except ControlClientError as exc:
            raise ConfigError(str(exc)) from None
        finally:
            pass
        try:
            print(f"TX {spec.tx_host}:{spec.control_port} sources:")
            for sid in ready.get("sources", []):
                port = ready.get("ports", {}).get(sid)
                print(f"  {sid:<14} port {port}")
            if not ready.get("sources"):
                print("  (TX has no configured sources)")
        finally:
            client.close()
        return 0

    spec = build_rx_spec(args, cfg, env, config_path)
    print(format_rx_plan(spec, dry_run=args.dry_run))

    _confirm_record_overwrite(spec, args)

    if args.dry_run:
        if args.print_argv:
            engine = engine_for(spec.engine)
            try:
                processes = engine.describe_rx_argv(spec)
            except NotImplementedError as exc:
                raise ConfigError(str(exc)) from None
            for name, argv in processes:
                if isinstance(argv, str):
                    text = argv
                else:
                    text = " ".join(shlex.quote(part) for part in argv)
                print(f"{name}: {text}")
        return 0

    if spec.mode == "listen":
        engine = engine_for(spec.engine)
        handle = engine.build_rx(spec)
        return run_streaming("rx", handle, no_ui=getattr(args, "no_ui", False))

    # interactive: control client drives selection, then media pipelines
    engine = engine_for(spec.engine)
    client = ControlClient(spec.tx_host, spec.control_port)
    try:
        try:
            ready = client.connect()
        except ControlClientError as exc:
            raise ConfigError(str(exc)) from None
        available = ready.get("sources", [])
        ports = ready.get("ports", {})
        print(
            f"rx: connected to {spec.tx_host}:{spec.control_port} — "
            f"TX sources: {', '.join(available) or '(none)'}"
        )
        chosen = spec.sources or _interactive_prompt(available)
        invalid = [sid for sid in chosen if sid not in available]
        if invalid:
            raise ConfigError(
                f"sources not available on TX: {', '.join(invalid)} "
                f"(available: {', '.join(available) or 'none'})"
            )
        try:
            status = client.select(chosen)
        except ControlRequestError as exc:
            raise ConfigError(f"TX rejected selection: {exc}") from None
        per_source = status.get("per_source", {})
        last_error = status.get("last_error")
        if last_error:
            print(
                f"rx: TX reported an error on {last_error['source']}: "
                f"{last_error['message']}"
            )
        active = [
            sid
            for sid in chosen
            if per_source.get(sid) in ("streaming", "running", "starting")
        ]
        if not active:
            raise ConfigError(
                "no selected source started on TX"
                + (f" (last error: {last_error})" if last_error else "")
            )
        print(f"rx: active sources: {', '.join(active)}")
        handles = [
            engine.build_rx_source(
                sid,
                ports.get(sid, spec.base_port),
                spec.bind,
                not spec.headless,
                _record_path(spec, sid),
            )
            for sid in active
        ]
        composite = CompositeHandle(
            [proc for handle in handles for proc in handle.processes]
        )
        return run_streaming("rx", composite, no_ui=getattr(args, "no_ui", False))
    finally:
        client.send_stop()
        client.close()
