"""Configuration resolution for the GStreamer TX engine.

Thermal cameras use the shared local-camera templates (templates/camera) and
the shared loader in tools/config/load.py. The go2 source is a network RTP
source and is configured only through CLI flags, so no template is used.
"""

from __future__ import annotations

import importlib.util
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

DEFAULT_GO2_ADDRESS = "230.1.1.1"
DEFAULT_GO2_SOURCE_PORT = 1720
DEFAULT_GO2_LATENCY_MS = 10
DEFAULT_GO2_BUFFER_SIZE = 524288
DEFAULT_PORT = 1234
DEFAULT_CONTROL_PORT = 1236
DEFAULT_ENCODER = "auto"
ENCODER_CHOICES = ("auto", "x264enc", "nvv4l2h264enc")


class TxConfigError(Exception):
    """Raised when TX configuration is invalid or cannot be resolved."""


def _load_shared_config() -> Any:
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "tools" / "config" / "load.py"
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location(
                "camera_stream_config", candidate
            )
            if spec is None or spec.loader is None:
                raise TxConfigError("tools/config/load.py could not be loaded.")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise TxConfigError("tools/config/load.py was not found.")


_shared = _load_shared_config()


@dataclass(frozen=True)
class Go2Config:
    address: str
    source_port: int
    interface: str | None
    latency_ms: int = DEFAULT_GO2_LATENCY_MS
    buffer_size: int = DEFAULT_GO2_BUFFER_SIZE


@dataclass(frozen=True)
class ThermalConfig:
    camera: str
    profile: str
    device: str
    capture_width: int
    capture_height: int
    output_width: int
    output_height: int
    fps: int
    bitrate_kbps: int
    gop: int
    encoder: str = DEFAULT_ENCODER


@dataclass(frozen=True)
class Endpoint:
    host: str
    port: int
    explicit_port: bool = False


@dataclass(frozen=True)
class Destination:
    endpoints: tuple[Endpoint, ...]
    broadcast: bool
    broadcast_address: str | None

    def describe(self) -> dict[str, Any]:
        if self.broadcast:
            return {"broadcast": True, "broadcast_address": self.broadcast_address}
        return {
            "broadcast": False,
            "destinations": [f"{ep.host}:{ep.port}" for ep in self.endpoints],
        }


@dataclass(frozen=True)
class OutputPlan:
    """Where one source sends its MPEG-TS datagrams."""

    port: int
    targets: tuple[tuple[str, int], ...]
    broadcast: bool = False

    def describe(self) -> dict[str, Any]:
        if self.broadcast:
            host, port = self.targets[0]
            return {"port": port, "broadcast": True, "target": f"{host}:{port}"}
        return {
            "port": self.port,
            "broadcast": False,
            "targets": [f"{host}:{port}" for host, port in self.targets],
        }


def resolve_destination(
    dest_values: Iterable[str] | None,
    broadcast: bool,
    broadcast_address: str | None,
    base_port: int,
) -> Destination:
    destinations: list[str] = []
    for value in dest_values or []:
        for part in str(value).split(","):
            part = part.strip()
            if part:
                destinations.append(part)

    try:
        if not broadcast and not destinations:
            default_dest = _shared.resolve_credential("", "RX_HOST")
            if default_dest:
                destinations = [default_dest]
        destinations = [_shared.resolve_endpoint(value) for value in destinations]
        if broadcast_address is None:
            bcast = (
                _shared.resolve_credential("", "BROADCAST_ADDRESS")
                or "255.255.255.255"
            )
        elif not str(broadcast_address).strip():
            raise TxConfigError("--broadcast-address must not be empty.")
        else:
            bcast = _shared.resolve_credential(broadcast_address)
    except _shared.CredentialError as exc:
        raise TxConfigError(str(exc)) from exc

    if not bcast:
        raise TxConfigError("--broadcast-address must not be empty.")
    if broadcast and destinations:
        raise TxConfigError("--broadcast and --dest cannot be used together.")
    if not broadcast and not destinations:
        raise TxConfigError("--dest is required, or use --broadcast.")

    endpoints: list[Endpoint] = []
    if not broadcast:
        for value in destinations:
            host, port, explicit = _parse_endpoint(value, base_port)
            endpoints.append(Endpoint(host, port, explicit))
    return Destination(
        endpoints=tuple(endpoints),
        broadcast=bool(broadcast),
        broadcast_address=bcast,
    )


def _parse_endpoint(value: str, default_port: int) -> tuple[str, int, bool]:
    host = value
    port = default_port
    explicit = False
    if ":" in value:
        host, port_text = value.rsplit(":", 1)
        if ":" in host:
            raise TxConfigError(f"Invalid destination '{value}'.")
        if not re.fullmatch(r"[0-9]+", port_text):
            raise TxConfigError(f"Invalid destination port in '{value}'.")
        port = int(port_text)
        explicit = True
    if not host:
        raise TxConfigError(f"Invalid destination '{value}'.")
    if not 1 <= port <= 65535:
        raise TxConfigError(f"Invalid destination port in '{value}'.")
    return host, port, explicit


def resolve_go2_config(
    address: str,
    source_port: int,
    interface: str | None,
    latency_ms: int = DEFAULT_GO2_LATENCY_MS,
) -> Go2Config:
    if not isinstance(address, str) or not address.strip():
        raise TxConfigError("--go2-address must not be empty.")
    if not 1 <= int(source_port) <= 65535:
        raise TxConfigError("--go2-source-port must be between 1 and 65535.")
    if int(latency_ms) <= 0:
        raise TxConfigError("--go2-latency-ms must be a positive integer.")
    iface = interface.strip() if isinstance(interface, str) and interface.strip() else None
    return Go2Config(
        address=address.strip(),
        source_port=int(source_port),
        interface=iface,
        latency_ms=int(latency_ms),
    )


def resolve_thermal_config(
    camera: str | None,
    profile: str | None,
    bitrate_kbps: int,
    gop: int,
    encoder: str = DEFAULT_ENCODER,
) -> ThermalConfig | None:
    if not camera:
        return None
    if encoder not in ENCODER_CHOICES:
        raise TxConfigError(
            f"Unknown thermal encoder '{encoder}'; expected one of: "
            f"{', '.join(ENCODER_CHOICES)}."
        )
    if int(bitrate_kbps) < 0:
        raise TxConfigError("--bitrate must be 0 (follow profile) or positive.")
    if int(gop) < 0:
        raise TxConfigError("--gop must be 0 (follow fps) or positive.")
    try:
        settings = _shared.get_camera_profile(camera, profile)
    except _shared.ConfigError as exc:
        raise TxConfigError(str(exc)) from exc

    selected_bitrate = (
        int(bitrate_kbps) if int(bitrate_kbps) > 0 else int(settings["bitrate_kbps"])
    )
    fps = int(settings["fps"])
    selected_gop = int(gop) if int(gop) > 0 else int(settings.get("gop", fps))
    return ThermalConfig(
        camera=camera,
        profile=str(settings["profile"]),
        device=str(settings["device"]),
        capture_width=int(settings["capture"]["width"]),
        capture_height=int(settings["capture"]["height"]),
        output_width=int(settings["output"]["width"]),
        output_height=int(settings["output"]["height"]),
        fps=fps,
        bitrate_kbps=selected_bitrate,
        gop=selected_gop,
        encoder=encoder,
    )


def resolve_token(value: str | None) -> str | None:
    if value is None:
        return None
    if not str(value).strip():
        raise TxConfigError("--token must not be empty.")
    try:
        resolved = _shared.resolve_credential(value)
    except _shared.CredentialError as exc:
        raise TxConfigError(str(exc)) from exc
    if not resolved:
        raise TxConfigError("--token resolved to an empty value.")
    return resolved


def resolve_output_plans(
    destination: Destination,
    go2_port: int,
    thermal_port: int,
) -> tuple[OutputPlan, OutputPlan]:
    if destination.broadcast:
        address = destination.broadcast_address
        assert address is not None
        go2 = OutputPlan(
            port=go2_port,
            targets=((address, go2_port),),
            broadcast=True,
        )
        thermal = OutputPlan(
            port=thermal_port,
            targets=((address, thermal_port),),
            broadcast=True,
        )
        return go2, thermal

    go2_targets: list[tuple[str, int]] = []
    thermal_targets: list[tuple[str, int]] = []
    for endpoint in destination.endpoints:
        if endpoint.explicit_port:
            go2_target = (endpoint.host, endpoint.port)
            thermal_target = (endpoint.host, endpoint.port + 1)
            if not 1 <= thermal_target[1] <= 65535:
                raise TxConfigError(
                    f"Thermal port derived from destination '{endpoint.host}:"
                    f"{endpoint.port}' is out of range."
                )
        else:
            go2_target = (endpoint.host, go2_port)
            thermal_target = (endpoint.host, thermal_port)
        go2_targets.append(go2_target)
        thermal_targets.append(thermal_target)
    return (
        OutputPlan(port=go2_port, targets=tuple(go2_targets), broadcast=False),
        OutputPlan(port=thermal_port, targets=tuple(thermal_targets), broadcast=False),
    )
