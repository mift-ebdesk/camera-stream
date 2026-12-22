"""Friendly verbs over the same core: setup / start / status / stop.

Verbs own no streaming logic — `start` dispatches to the exact same
cmd_tx/cmd_rx/cmd_relay functions the noun commands use, with a namespace
built from config defaults. The only verb-owned state is the pidfile
registry (runtime/pidstate.py) so `status`/`stop` can find local instances.
"""

from __future__ import annotations

import argparse
import os
import signal
import time
from types import SimpleNamespace

from camstream.cli.rx import cmd_rx
from camstream.cli.relay import cmd_relay
from camstream.cli.tx import cmd_tx
from camstream.config.loader import CamStreamEnv, ConfigError, load_config
from camstream.control import ControlClient, ControlClientError, ControlRequestError
from camstream.runtime import pidstate

ROLES = ("tx", "rx", "relay")


def _verbs_error(message: str) -> None:
    """Raise a user-facing error through the standard handler (no traceback)."""
    raise ConfigError(message)


# ---------------------------------------------------------------------------
# setup
# ---------------------------------------------------------------------------


def cmd_setup(args: argparse.Namespace) -> int:
    from camstream.ui.wizard import run_setup

    return run_setup(args)


# ---------------------------------------------------------------------------
# start
# ---------------------------------------------------------------------------


def _dispatch_namespace(args: argparse.Namespace, role: str) -> SimpleNamespace:
    """Superset namespace covering every attribute the role commands touch.

    Role behavior comes from the config (sources, mode, destinations are
    whatever the user configured); verbs add nothing.
    """
    return SimpleNamespace(
        command=role,
        config=args.config,
        engine="auto",
        dry_run=bool(getattr(args, "dry_run", False)),
        debug=getattr(args, "debug", False),
        verbose=getattr(args, "verbose", False),
        yes=True,
        no_ui=getattr(args, "no_ui", False),
        # queries off
        list_sources=False,
        print_port_map=False,
        print_argv=False,
        # role flags: config-driven, everything explicit stays default
        source=None,
        all=False,
        camera=None,
        fake_sources=None,
        no_control=False,
        idle_timeout=None,
        control_port=None,
        token=None,
        token_env=None,
        dest=None,
        broadcast=False,
        broadcast_address=None,
        profile=None,
        bitrate=None,
        gop=None,
        encoder=None,
        port=None,
        source_port=None,
        preview=None,
        tx_host=None,
        listen=False,
        bind=None,
        headless=False,
        record=None,
        record_dir=None,
    )


def _run_role(role: str, namespace: SimpleNamespace) -> int:
    if role == "tx":
        return int(cmd_tx(namespace) or 0)
    if role == "rx":
        return int(cmd_rx(namespace) or 0)
    if role == "relay":
        return int(cmd_relay(namespace) or 0)
    raise ConfigError(f"unknown role {role!r}")


def cmd_start(args: argparse.Namespace) -> int:
    cfg, _ = load_config(args.config)
    role = cfg.get("role")
    if role not in ROLES:
        raise ConfigError(
            "no role in config: run `camstream setup` first (it writes "
            "`role = \"tx|rx|relay\"`), or use the noun commands directly "
            "(camstream tx|rx|relay)"
        )
    if getattr(args, "dry_run", False):
        return _run_role(role, _dispatch_namespace(args, role))

    pidstate.write_state(role, os.getpid(), config_path=args.config)
    try:
        return _run_role(role, _dispatch_namespace(args, role))
    finally:
        pidstate.clear_state(role, config_path=args.config)


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------


def cmd_status(args: argparse.Namespace) -> int:
    tx_host = getattr(args, "tx_host", None)
    if tx_host:
        cfg, _ = load_config(args.config)
        env = CamStreamEnv()
        host = env.resolve(tx_host, "TX_HOST")[0]
        if not host:
            raise ConfigError(f"cannot resolve TX host {tx_host!r}")
        port = int(
            getattr(args, "control_port", None) or cfg["ports"]["control"]
        )
        token = env.token(getattr(args, "token", None))
        client = ControlClient(host, port)
        try:
            ready = client.connect()
            if token:
                client.hello(token)
            status = client.status()
        except (ControlClientError, ControlRequestError) as exc:
            raise ConfigError(f"status via control failed: {exc}") from None
        finally:
            client.close()
        print(f"TX {host}:{port}  state={status.get('state')}")
        configured = ready.get("sources", [])
        print(f"  configured: {', '.join(configured) or '(none)'}")
        for sid, state in sorted(status.get("per_source", {}).items()):
            port_map = status.get("ports", {}).get(sid, "-")
            print(f"  {sid:<14} :{port_map}  {state}")
        return 0

    found = False
    for role in ROLES:
        state = pidstate.read_state(role, config_path=args.config)
        if state is not None:
            found = True
            extra = state.get("sources") or state.get("role")
            print(
                f"{role}: pid={state['pid']} started={state.get('started')} "
                f"({extra if extra else 'running'})"
            )
    if not found:
        print(
            "no running camera-stream instance on this host "
            "(for a remote TX: camstream status --tx-host HOST)"
        )
        return 1
    return 0


# ---------------------------------------------------------------------------
# stop
# ---------------------------------------------------------------------------


def cmd_stop(args: argparse.Namespace) -> int:
    tx_host = getattr(args, "tx_host", None)
    if tx_host:
        cfg, _ = load_config(args.config)
        env = CamStreamEnv()
        host = env.resolve(tx_host, "TX_HOST")[0]
        if not host:
            raise ConfigError(f"cannot resolve TX host {tx_host!r}")
        port = int(
            getattr(args, "control_port", None) or cfg["ports"]["control"]
        )
        token = env.token(getattr(args, "token", None))
        client = ControlClient(host, port)
        try:
            client.connect()
            if token:
                client.hello(token)
            client.send_stop()
            status = client.status()
            print(
                f"TX {host}:{port} stopped — state={status.get('state')} "
                f"active={status.get('active')}"
            )
        except (ControlClientError, ControlRequestError) as exc:
            raise ConfigError(f"stop via control failed: {exc}") from None
        finally:
            client.close()
        return 0

    stopped_any = False
    for role in ROLES:
        state = pidstate.read_state(role, config_path=args.config)
        if state is None:
            continue
        pid = state["pid"]
        try:
            os.kill(pid, signal.SIGINT)
        except ProcessLookupError:
            pidstate.clear_state(role, config_path=args.config)
            continue
        deadline = time.monotonic() + 10.0
        while pidstate.pid_alive(pid) and time.monotonic() < deadline:
            time.sleep(0.2)
        pidstate.clear_state(role, config_path=args.config)
        print(f"{role}: stopped (pid {pid})")
        stopped_any = True
    if not stopped_any:
        print(
            "nothing to stop on this host "
            "(for a remote TX: camstream stop --tx-host HOST)"
        )
        return 1
    return 0
