"""Pipeline specifications and builders.

``SourceSpec`` / ``TxSpec`` / ``RxSpec`` / ``RelaySpec`` are engine-agnostic
descriptions of what to run. The builders turn (CLI args + config +
local.env credentials) into validated specs; engines (M2/M3) turn specs into
pipelines. ``--dry-run`` renders specs via :func:`format_plan` — the plan is
built by the same code path a real run uses, so it cannot drift.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from camstream.cameras import (
    BUILTIN_NAMES,
    ResolvedProfile,
    load_camera_profile,
    resolve_profile,
)
from camstream.config.loader import CamStreamEnv, ConfigError
from camstream.contract import (
    DEFAULT_CONTROL_PORT,
    DEFAULT_MEDIA_BASE_PORT,
    ContractError,
    check_total_bitrate,
    is_private_ipv4,
    media_ports,
)
from camstream.engines.base import detect_engine

ADHOC_PREFIXES = ("v4l2", "rtp", "test")
DEFAULT_RTP_PORT = 1720
SOURCE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def slugify(text: str, fallback: str = "src") -> str:
    """Turn free text into a safe source id (letters/digits/`_`/`-`)."""
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", text.strip()).strip("-").lower()
    slug = re.sub(r"-{2,}", "-", slug)
    return slug or fallback


def validate_source_id(sid: str) -> str:
    """Reject ids that collide with ad-hoc token syntax or TOML/CLI limits."""
    if not SOURCE_ID_RE.match(sid) or any(ch in sid for ch in ":=@"):
        raise ConfigError(
            f"invalid source id {sid!r}: use letters, digits, dots, dashes or "
            f"underscores (no ':', '=', '@', spaces)"
        )
    return sid


def parse_source_token(token: str, plain_as_camera: bool = False) -> SourceSpec:
    """Parse ``[name=]type:arg[@iface]`` into a :class:`SourceSpec`.

    Forms: ``test:NAME`` · ``v4l2:DEVICE`` · ``rtp:ADDR[:PORT][@IFACE]``.
    With ``plain_as_camera=True`` (setup wizard), a bare token is a camera
    profile name: ``thermal`` -> ``type="v4l2", camera="thermal"`` with a
    slugified id. Ids are always validated; the ``name=`` prefix overrides
    the derived id.
    """
    name_given: str | None = None
    head, eq, tail = token.partition("=")
    if eq:
        candidate = head.strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", candidate):
            raise ConfigError(
                f"invalid source name {candidate!r} in {token!r}: use letters, "
                f"digits, dots, dashes, underscores"
            )
        name_given = candidate
        rest = tail
    else:
        rest = token

    prefix, sep, arg = rest.partition(":")
    if not sep:
        if plain_as_camera:
            # plain token: camera profile name, e.g. from `cameras list`
            sid = name_given or validate_source_id(
                slugify(token, fallback="camera")
            )
            return SourceSpec(id=sid, type="v4l2", camera=token)
        raise ConfigError(
            f"unknown source {token!r}: not a config id and not an ad-hoc "
            f"spec (ad-hoc forms: v4l2:DEVICE, rtp:ADDR[:PORT], test:NAME)"
        )
    if prefix == "test":
        if not arg:
            raise ConfigError(f"test source needs a name: test:NAME")
        sid = name_given or validate_source_id(slugify(arg, fallback="test"))
        return SourceSpec(id=sid, type="test")
    if prefix == "v4l2":
        if not arg:
            raise ConfigError(f"v4l2 source needs a device: v4l2:DEVICE")
        sid = name_given or validate_source_id(
            slugify(Path(arg).name, fallback="camera")
        )
        return SourceSpec(id=sid, type="v4l2", device=rest[len(prefix) + 1:])
    if prefix == "rtp":
        addr_part, at, iface_part = arg.partition("@")
        host, _, port_text = addr_part.partition(":")
        if not host:
            raise ConfigError(f"rtp source needs an address: rtp:ADDR[:PORT]")
        try:
            port = int(port_text) if port_text else DEFAULT_RTP_PORT
        except ValueError:
            raise ConfigError(f"invalid rtp port in {token!r}") from None
        sid = name_given or validate_source_id(
            slugify(f"rtp-{host}-{port}", fallback="rtp")
        )
        return SourceSpec(
            id=sid, type="rtp", address=host, port=port, iface=iface_part or None
        )
    raise ConfigError(
        f"unknown ad-hoc source prefix {prefix!r} in {token!r} "
        f"(valid: {', '.join(ADHOC_PREFIXES)})"
    )


# --------------------------------------------------------------------------
# Source model
# --------------------------------------------------------------------------


@dataclass
class SourceSpec:
    """One streamable source (engine-agnostic)."""

    id: str
    type: str  # v4l2 | rtp | test
    camera: str | None = None  # v4l2: profile name in config/cameras/
    device: str | None = None  # v4l2: explicit device path (ad-hoc)
    address: str | None = None  # rtp: multicast/unicast address
    port: int | None = None  # rtp: ingress port
    iface: str | None = None  # rtp: multicast interface
    latency_ms: int = 10
    fake: bool = False  # verification: replace capture with a test source
    profile: str | None = None  # v4l2: --profile override
    bitrate_kbps: int | None = None  # --bitrate override
    gop: int | None = None  # --gop override
    encoder: str | None = None  # --encoder override (v4l2)
    size: str | None = None  # test: e.g. "1280x720"
    rate: int = 30  # test: fps

    def describe(self, resolved: ResolvedProfile | None) -> str:
        if self.type == "v4l2":
            if resolved:
                return (
                    f"camera={self.camera or self.device} "
                    f"{resolved.name} {resolved.output_size}@{resolved.fps} "
                    f"{resolved.bitrate_kbps} kbps"
                )
            return f"camera={self.camera or self.device}"
        if self.type == "rtp":
            parts = [f"{self.address}:{self.port}"]
            if self.iface:
                parts.append(f"iface={self.iface}")
            return " ".join(parts)
        return f"testsrc {self.size or ''} @{self.rate}".strip()


def parse_adhoc_source(token: str) -> SourceSpec:
    """Backward-compatible alias for :func:`parse_source_token`."""
    return parse_source_token(token)


def source_from_config(sid: str, raw: dict[str, Any]) -> SourceSpec:
    return SourceSpec(
        id=sid,
        type=raw["type"],
        camera=raw.get("camera"),
        device=raw.get("device"),
        address=raw.get("address"),
        port=raw.get("port"),
        iface=raw.get("iface"),
        latency_ms=int(raw.get("latency_ms", 10)),
        size=raw.get("size"),
        rate=int(raw.get("rate", 30)),
    )


# --------------------------------------------------------------------------
# Role specs
# --------------------------------------------------------------------------


@dataclass
class ResolvedDest:
    ip: str
    port: int | None = None  # None = per-source map port
    source_note: str | None = None  # credential key it came from, if any

    def describe(self, example_port: int | None = None) -> str:
        port = self.port if self.port is not None else example_port
        text = f"{self.ip}:{port}" if port else self.ip
        if self.source_note:
            text += f" [from {self.source_note}]"
        return text


@dataclass
class TxSpec:
    engine: str
    sources: list[SourceSpec]
    port_map: dict[str, int]
    base_port: int
    destinations: list[ResolvedDest]
    broadcast: bool
    mode: str  # interactive | static
    control_port: int
    idle_timeout: float
    token: str | None
    max_mbps: float
    guard_ok: bool
    guard_message: str
    config_path: str
    preview: bool = False
    resolved_profiles: dict[str, ResolvedProfile] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    @property
    def source_ids(self) -> list[str]:
        return [s.id for s in self.sources]


@dataclass
class RxSpec:
    engine: str
    mode: str  # interactive | listen
    tx_host: str | None
    tx_host_note: str | None
    control_port: int
    token: str | None
    bind: str
    sources: list[str]
    port_map: dict[str, int] | None  # None until TX advertises it (interactive)
    base_port: int
    headless: bool
    record_template: str | None
    record_dir: Path
    config_path: str


@dataclass
class RelaySpec:
    source_ip: str
    source_port: int
    destinations: list[ResolvedDest]
    broadcast: bool
    bind: str
    listen_port: int
    preview_port: int | None
    config_path: str


# --------------------------------------------------------------------------
# Builders (CLI args + config + credentials -> spec)
# --------------------------------------------------------------------------


def _selected_source_ids(args: Any, cfg: dict[str, Any]) -> list[str]:
    """Resolve --source / --camera / --all / config default, with errors."""
    explicit: list[str] = []
    for chunk in getattr(args, "source", None) or []:
        explicit.extend(part.strip() for part in chunk.split(",") if part.strip())
    explicit = [t for t in explicit if t]

    camera = getattr(args, "camera", None)
    if explicit and camera:
        raise ConfigError("use --source or --camera, not both")

    all_flag = getattr(args, "all", False)
    if explicit and all_flag or camera and all_flag:
        raise ConfigError("use --all or explicit sources, not both")

    if explicit:
        return explicit
    if camera:
        return [camera]
    if all_flag:
        declared = cfg.get("tx", {}).get("sources") or []
        ids = declared or sorted(cfg.get("sources", {}))
        if not ids:
            raise ConfigError(
                "--all requested but no sources exist: define [sources.*] in "
                "the config or pass --source"
            )
        return ids
    declared = cfg.get("tx", {}).get("sources") or []
    if declared:
        return list(declared)
    raise ConfigError(
        "no sources selected: pass --source ID[,ID] / --all / --camera NAME, "
        "or set [tx].sources in the config (see: --list-sources)"
    )


def build_sources(
    args: Any,
    cfg: dict[str, Any],
    cameras_dir: Path,
) -> list[SourceSpec]:
    ids = _selected_source_ids(args, cfg)
    config_sources: dict[str, dict[str, Any]] = cfg.get("sources", {})
    specs: list[SourceSpec] = []
    seen: set[str] = set()

    fake_names: list[str] = []
    for chunk in getattr(args, "fake_sources", None) or []:
        fake_names.extend(p.strip() for p in chunk.split(",") if p.strip())

    for token in ids:
        head, colon, _ = token.partition(":")
        if "=" in token and head in ADHOC_PREFIXES:
            spec = parse_source_token(token)
        elif token in config_sources:
            spec = source_from_config(token, config_sources[token])
        elif colon and head in ADHOC_PREFIXES:
            spec = parse_source_token(token)
        else:
            known = ", ".join(sorted(config_sources)) or "(none)"
            raise ConfigError(
                f"unknown source {token!r} (config sources: {known}; ad-hoc "
                f"forms: v4l2:DEVICE, rtp:ADDR[:PORT], test:NAME; see "
                f"--list-sources)"
            )
        if spec.id in seen:
            raise ConfigError(
                f"duplicate source id {spec.id!r}; rename one of them (ids "
                f"must be unique: they key the port map)"
            )
        seen.add(spec.id)

        # v4l2 CLI overrides
        if spec.type == "v4l2":
            if camera := getattr(args, "profile", None):
                spec.profile = camera
            if (bitrate := getattr(args, "bitrate", None)) is not None:
                spec.bitrate_kbps = int(bitrate)
            if (gop := getattr(args, "gop", None)) is not None:
                spec.gop = int(gop)
            if encoder := getattr(args, "encoder", None):
                spec.encoder = encoder
        if token in fake_names or spec.id in fake_names:
            spec.fake = True

        specs.append(spec)

    missing_fake = [n for n in fake_names if n not in seen and n not in ids]
    if missing_fake:
        raise ConfigError(
            f"--fake-sources names unknown source(s): {', '.join(missing_fake)} "
            f"(selected: {', '.join(s.id for s in specs)})"
        )
    return specs


def resolve_v4l2_profiles(
    sources: list[SourceSpec], cameras_dir: Path
) -> dict[str, ResolvedProfile]:
    """Attach ResolvedProfile to every non-fake v4l2 source (returns by id)."""
    resolved: dict[str, ResolvedProfile] = {}
    profile_cache: dict[str, dict[str, Any] | None] = {}
    for spec in sources:
        if spec.type != "v4l2" or spec.fake:
            continue
        camera = spec.camera
        if camera:
            if camera not in profile_cache:
                profile_cache[camera] = load_camera_profile(cameras_dir, camera)
            camera_profile = profile_cache[camera]
        else:
            camera_profile = None
            if spec.profile is not None and spec.profile not in BUILTIN_NAMES:
                raise ConfigError(
                    f"--profile {spec.profile!r} on ad-hoc device source "
                    f"{spec.id!r} needs a camera profile; built-ins: "
                    f"{', '.join(BUILTIN_NAMES)}"
                )
        resolved[spec.id] = resolve_profile(
            camera_profile,
            spec.profile,
            camera=camera or "",
            bitrate_override=spec.bitrate_kbps,
            gop_override=spec.gop,
        )
    return resolved


def _parse_port_overrides(values: list[str] | None) -> dict[str, int]:
    overrides: dict[str, int] = {}
    for chunk in values or []:
        text = chunk.strip()
        if not text:
            continue
        key, sep, port = text.partition("=")
        if not sep or not key or not port.isdigit():
            raise ConfigError(
                f"--source-port expects ID=PORT, got {text!r}"
            )
        overrides[key] = int(port)
    return overrides


def build_tx_spec(
    args: Any,
    cfg: dict[str, Any],
    env: CamStreamEnv,
    cameras_dir: Path,
    config_path: Path,
) -> TxSpec:
    engine = detect_engine(getattr(args, "engine", "auto"))
    sources = build_sources(args, cfg, cameras_dir)
    resolved_profiles = resolve_v4l2_profiles(sources, cameras_dir)

    base = int(getattr(args, "port", None) or cfg["ports"]["media_base"])
    try:
        port_map = media_ports(
            (s.id for s in sources),
            base=base,
            overrides=_parse_port_overrides(getattr(args, "source_port", None)),
        )
    except ContractError as exc:
        raise ConfigError(str(exc)) from exc

    broadcast = bool(getattr(args, "broadcast", False))
    destinations: list[ResolvedDest] = []
    dest_values = getattr(args, "dest", None) or []
    flat: list[str] = []
    for chunk in dest_values:
        flat.extend(p.strip() for p in chunk.split(",") if p.strip())
    if not flat and not broadcast:
        # config-driven destinations ([tx].destinations) — credential keys or
        # literal IP[:PORT]; CLI flags win when provided (P5)
        flat = [str(v) for v in cfg.get("tx", {}).get("destinations") or []]
    if broadcast and flat:
        raise ConfigError("--dest and --broadcast cannot be combined")
    if broadcast:
        address, note = env.resolve(
            getattr(args, "broadcast_address", None), "BROADCAST_ADDRESS"
        )
        if not address:
            raise ConfigError(
                "no broadcast address: pass --broadcast-address or set "
                "BROADCAST_ADDRESS in config/local.env"
            )
        destinations.append(ResolvedDest(ip=address, port=None, source_note=note))
    else:
        for value in flat:
            host, _, port_text = value.partition(":")
            resolved, note = env.resolve(host, "RX_HOST")
            if not resolved:
                raise ConfigError(
                    f"cannot resolve destination {value!r}: literal IP or a "
                    f"key from config/local.env (keys: "
                    f"{', '.join(sorted(env.values)) or 'none loaded'})"
                )
            destinations.append(
                ResolvedDest(
                    ip=resolved,
                    port=int(port_text) if port_text else None,
                    source_note=note,
                )
            )
    if not destinations:
        raise ConfigError(
            "no destination: pass --dest IP[:PORT] (repeatable) or "
            "--broadcast; tip: set RX_HOST in config/local.env to use --dest "
            "RX_HOST"
        )

    static = bool(getattr(args, "no_control", False)) or cfg["tx"]["mode"] == "static"
    token = env.token(getattr(args, "token", None))
    if getattr(args, "token_env", None):
        token, _ = env.resolve(None, args.token_env)

    # Link-budget guard: unicast counts bitrate x destinations.
    ndest = 1 if broadcast else len(destinations)
    per_source = [
        resolved_profiles[s.id].bitrate_kbps * ndest
        if s.id in resolved_profiles and not broadcast
        else resolved_profiles[s.id].bitrate_kbps
        if s.id in resolved_profiles
        else None
        for s in sources
    ]
    max_mbps = float(cfg["link"]["max_mbps"])
    guard_ok, _total, guard_message = check_total_bitrate(per_source, int(max_mbps))

    return TxSpec(
        engine=engine,
        sources=sources,
        port_map=port_map,
        base_port=base,
        destinations=destinations,
        broadcast=broadcast,
        mode="static" if static else "interactive",
        control_port=int(
            getattr(args, "control_port", None) or cfg["ports"]["control"]
        ),
        idle_timeout=float(
            getattr(args, "idle_timeout", None) or cfg["tx"]["idle_timeout"]
        ),
        token=token,
        max_mbps=max_mbps,
        guard_ok=guard_ok,
        guard_message=guard_message,
        config_path=str(config_path),
        preview=bool(getattr(args, "preview", False)),
        resolved_profiles=resolved_profiles,
    )


def build_rx_spec(
    args: Any,
    cfg: dict[str, Any],
    env: CamStreamEnv,
    config_path: Path,
) -> RxSpec:
    engine = detect_engine(getattr(args, "engine", "auto"))
    listen = bool(getattr(args, "listen", False))

    sources: list[str] = []
    for chunk in getattr(args, "source", None) or []:
        sources.extend(p.strip() for p in chunk.split(",") if p.strip())

    tx_host = tx_note = None
    if not listen:
        tx_host, tx_note = env.resolve(
            getattr(args, "tx_host", None), "TX_HOST"
        )
        if not tx_host:
            raise ConfigError(
                "no TX host: pass --tx-host IP or set TX_HOST in "
                "config/local.env; or use --listen for static receive"
            )

    base = int(getattr(args, "port", None) or cfg["ports"]["media_base"])
    port_map: dict[str, int] | None = None
    if listen:
        ids = sources or []
        if not ids:
            raise ConfigError(
                "--listen needs to know what to expect: pass --source ID[,ID] "
                "(interactive mode learns the map from the TX instead)"
            )
        try:
            port_map = media_ports(
                ids,
                base=base,
                overrides=_parse_port_overrides(getattr(args, "source_port", None)),
            )
        except ContractError as exc:
            raise ConfigError(str(exc)) from exc

    record_dir = Path(
        getattr(args, "record_dir", None)
        or cfg["rx"]["record_dir"]
    ).expanduser()

    return RxSpec(
        engine=engine,
        mode="listen" if listen else "interactive",
        tx_host=tx_host,
        tx_host_note=tx_note,
        control_port=int(
            getattr(args, "control_port", None) or cfg["ports"]["control"]
        ),
        token=env.token(getattr(args, "token", None)),
        bind=getattr(args, "bind", None) or "0.0.0.0",
        sources=sources,
        port_map=port_map,
        base_port=base,
        headless=bool(getattr(args, "headless", False)),
        record_template=getattr(args, "record", None),
        record_dir=record_dir,
        config_path=str(config_path),
    )


def build_relay_spec(
    args: Any,
    cfg: dict[str, Any],
    env: CamStreamEnv,
    config_path: Path,
) -> RelaySpec:
    source_value: str = args.source
    host, _, port_text = source_value.partition(":")
    source_ip, note = env.resolve(host, "TX_HOST")
    if not source_ip:
        raise ConfigError(f"cannot resolve relay source {source_value!r}")
    if not is_private_ipv4(source_ip):
        raise ConfigError(
            f"relay source must be a private or loopback IPv4 address "
            f"(contract rule), got {source_ip!r}"
        )
    listen_port = int(getattr(args, "port", None) or (port_text or DEFAULT_MEDIA_BASE_PORT))

    broadcast = bool(getattr(args, "broadcast", False))
    destinations: list[ResolvedDest] = []
    flat: list[str] = []
    for chunk in getattr(args, "dest", None) or []:
        flat.extend(p.strip() for p in chunk.split(",") if p.strip())
    if broadcast and flat:
        raise ConfigError("--dest and --broadcast cannot be combined")
    if broadcast:
        address, bnote = env.resolve(
            getattr(args, "broadcast_address", None), "BROADCAST_ADDRESS"
        )
        if not address:
            raise ConfigError(
                "no broadcast address: pass --broadcast-address or set "
                "BROADCAST_ADDRESS in config/local.env"
            )
        destinations.append(ResolvedDest(ip=address, port=None, source_note=bnote))
    else:
        if not flat:
            raise ConfigError(
                "relay needs destinations: pass --dest IP[:PORT] (repeatable) "
                "or --broadcast"
            )
        for value in flat:
            dhost, _, dport = value.partition(":")
            resolved, dnote = env.resolve(dhost, "RX_HOST")
            if not resolved:
                raise ConfigError(
                    f"cannot resolve relay destination {value!r}: literal IP "
                    f"or a key from config/local.env"
                )
            if not is_private_ipv4(resolved):
                raise ConfigError(
                    f"relay destination must be private or loopback IPv4 "
                    f"(contract rule), got {resolved!r}"
                )
            destinations.append(
                ResolvedDest(
                    ip=resolved,
                    port=int(dport) if dport else None,
                    source_note=dnote,
                )
            )

    preview = getattr(args, "preview", None)
    return RelaySpec(
        source_ip=source_ip,
        source_port=int(port_text) if port_text else listen_port,
        destinations=destinations,
        broadcast=broadcast,
        bind=getattr(args, "bind", None) or "0.0.0.0",
        listen_port=listen_port,
        preview_port=int(preview) if preview else None,
        config_path=str(config_path),
    )


# --------------------------------------------------------------------------
# Dry-run plan rendering (same shape for every role)
# --------------------------------------------------------------------------


def format_tx_plan(spec: TxSpec, dry_run: bool = True) -> str:
    header = f"camera-stream plan{' (dry-run)' if dry_run else ''}"
    lines = [
        header,
        f"  command:      tx",
        f"  engine:       {spec.engine}",
        f"  config:       {spec.config_path}",
        (
            f"  mode:         {spec.mode} (control :{spec.control_port}, "
            f"idle-timeout {spec.idle_timeout:g}s)"
            if spec.mode == "interactive"
            else f"  mode:         static (no control channel)"
        ),
        f"  sources:      {len(spec.sources)}",
    ]
    for source in spec.sources:
        suffix = " [fake]" if source.fake else ""
        lines.append(
            f"    {source.id:<12} {source.type:<5} {source.describe(spec.resolved_profiles.get(source.id))}"
            f"{suffix}"
        )
    lines.append(f"  port map:     {' '.join(f'{k}={v}' for k, v in sorted(spec.port_map.items()))}")
    if spec.broadcast:
        lines.append(f"  broadcast:    {spec.destinations[0].describe()}")
    else:
        lines.append(f"  destinations: {len(spec.destinations)}")
        for dest in spec.destinations:
            lines.append(f"    {dest.describe(example_port=spec.base_port)}")
    lines.append(f"  bitrate:      {spec.guard_message}")
    for note in spec.notes:
        lines.append(f"  note:         {note}")
    return "\n".join(lines)


def format_rx_plan(spec: RxSpec, dry_run: bool = True) -> str:
    header = f"camera-stream plan{' (dry-run)' if dry_run else ''}"
    lines = [
        header,
        "  command:      rx",
        f"  engine:       {spec.engine}",
        f"  config:       {spec.config_path}",
    ]
    if spec.mode == "listen":
        lines.append("  mode:         listen (static, no control channel)")
        if spec.port_map:
            lines.append(
                f"  port map:     {' '.join(f'{k}={v}' for k, v in sorted(spec.port_map.items()))}"
            )
        lines.append(f"  sources:      {', '.join(spec.sources) or '(none)'}")
    else:
        lines.append(
            f"  mode:         interactive (control -> {spec.tx_host}"
            f"{':%d' % spec.control_port}; ports learned from TX `ready`)"
        )
        lines.append(
            f"  selection:    {', '.join(spec.sources) if spec.sources else 'prompt at runtime'}"
        )
    lines.append(f"  bind:         {spec.bind}")
    outputs = []
    if spec.record_template:
        outputs.append(f"record={spec.record_template} -> {spec.record_dir}")
    outputs.append("headless" if spec.headless else "display")
    lines.append(f"  output:       {', '.join(outputs)}")
    return "\n".join(lines)


def format_relay_plan(spec: RelaySpec, dry_run: bool = True) -> str:
    header = f"camera-stream plan{' (dry-run)' if dry_run else ''}"
    lines = [
        header,
        "  command:      relay",
        "  engine:       none (engine-free datagram forwarder)",
        f"  config:       {spec.config_path}",
        f"  source:       {spec.source_ip}:{spec.source_port}",
        f"  listen/bind:  :{spec.listen_port} @ {spec.bind}",
    ]
    if spec.broadcast:
        lines.append(f"  broadcast:    {spec.destinations[0].describe()}")
    else:
        lines.append(f"  destinations: {len(spec.destinations)}")
        for dest in spec.destinations:
            lines.append(f"    {dest.describe(example_port=spec.listen_port)}")
    if spec.preview_port:
        lines.append(f"  preview:      :{spec.preview_port} (local ffplay)")
    return "\n".join(lines)
