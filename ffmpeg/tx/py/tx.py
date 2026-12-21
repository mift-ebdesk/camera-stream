import argparse
import importlib.util
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from fractions import Fraction
from pathlib import Path

import av
import cv2


def _load_config():
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "tools" / "config" / "load.py"
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location("config_load", candidate)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise RuntimeError("tools/config/load.py was not found.")


config = _load_config()


BUILTIN_PROFILES = {
    "lr": {
        "capture": {
            "width": 640,
            "height": 480,
            "fallbacks": [{"width": 1280, "height": 720}],
        },
        "output": {"width": 640, "height": 360},
        "fps": 30,
        "bitrate_kbps": 1000,
        "gop": 30,
    },
    "hd": {
        "capture": {"width": 1280, "height": 720},
        "output": {"width": 1280, "height": 720},
        "fps": 30,
        "bitrate_kbps": 3000,
        "gop": 30,
    },
}
BUILTIN_DEFAULT_PROFILE = "hd"


def find_ffmpeg():
    ffmpeg = "ffmpeg"
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not shutil.which(ffmpeg) and local_app_data:
        package_root = os.path.join(local_app_data, "Microsoft", "WinGet", "Packages")
        if os.path.isdir(package_root):
            for root, dirs, files in os.walk(package_root):
                if "ffmpeg.exe" in files and "Gyan.FFmpeg" in root:
                    ffmpeg = os.path.join(root, "ffmpeg.exe")
                    break
    return ffmpeg


def detect_dshow_cameras():
    command = [
        find_ffmpeg(),
        "-hide_banner",
        "-list_devices",
        "true",
        "-f",
        "dshow",
        "-i",
        "dummy",
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    return re.findall(r'"([^"]+)"\s+\(video\)', result.stderr)


def resolve_camera_device(value):
    if re.fullmatch(r"[0-9]+", value):
        cameras = detect_dshow_cameras()
        index = int(value)
        if 0 <= index < len(cameras):
            return cameras[index]
        if not cameras:
            raise ValueError(
                f"Camera index '{value}' was not found; no DSHOW cameras were detected."
            )
        raise ValueError(f"Camera index '{value}' was not found.")
    return value


def resolve_tx_profile(camera_arg, profile_arg):
    if config.camera_exists(camera_arg):
        settings = config.get_camera_profile(
            camera_arg, profile_arg, os_name="windows"
        )
        device = settings["device"]
        profile_name = settings["profile"]
    else:
        profile_name = (
            str(profile_arg).strip()
            if profile_arg is not None and str(profile_arg).strip()
            else BUILTIN_DEFAULT_PROFILE
        )
        if profile_name not in BUILTIN_PROFILES:
            available = ", ".join(sorted(BUILTIN_PROFILES))
            raise config.CameraConfigError(
                f"Profile '{profile_name}' requires a camera profile JSON. "
                f"Built-in profiles without one: {available}. "
                "Run tools/camera to create a camera profile."
            )
        settings = BUILTIN_PROFILES[profile_name]
        device = resolve_camera_device(camera_arg)
    return settings, profile_name, device


def build_plan(args):
    settings, profile_name, camera = resolve_tx_profile(args.camera, args.profile)
    output = settings["output"]
    capture = settings["capture"]
    fps = int(settings["fps"])
    bitrate_kbps = (
        args.bitrate if args.bitrate > 0 else int(settings["bitrate_kbps"])
    )
    gop = args.gop if args.gop > 0 else int(settings.get("gop", fps))
    fallbacks = [
        (int(item["width"]), int(item["height"]))
        for item in capture.get("fallbacks", [])
    ]
    return {
        "camera": camera,
        "profile_name": profile_name,
        "capture_width": int(capture["width"]),
        "capture_height": int(capture["height"]),
        "capture_fallbacks": fallbacks,
        "width": int(output["width"]),
        "height": int(output["height"]),
        "fps": fps,
        "bitrate_kbps": bitrate_kbps,
        "gop": gop,
    }


def open_camera(camera, plan):
    last_error = None
    sizes = [(plan["capture_width"], plan["capture_height"])]
    sizes.extend(plan["capture_fallbacks"])
    for capture_width, capture_height in sizes:
        try:
            input_container = av.open(
                f"video={camera}",
                format="dshow",
                options={
                    "framerate": str(plan["fps"]),
                    "video_size": f"{capture_width}x{capture_height}",
                    "rtbufsize": "3041280",
                },
            )
            return input_container, (capture_width, capture_height)
        except Exception as exc:
            last_error = exc
    raise last_error


def split_destinations(values):
    result = []
    for value in values:
        for part in str(value).split(","):
            part = part.strip()
            if part:
                result.append(part)
    return result


def parse_endpoint(value, default_port):
    host = value
    port = default_port
    if ":" in value:
        host, port_text = value.rsplit(":", 1)
        if ":" in host:
            raise ValueError(f"Invalid destination '{value}'.")
        if not re.fullmatch(r"[0-9]+", port_text):
            raise ValueError(f"Invalid destination port in '{value}'.")
        port = int(port_text)
    if not host:
        raise ValueError(f"Invalid destination '{value}'.")
    if not 1 <= port <= 65535:
        raise ValueError(f"Invalid destination port in '{value}'.")
    return host, port


def relay_loop(sock, endpoints, stop_event):
    while not stop_event.is_set():
        try:
            data, _ = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except OSError:
            break
        for host, port in endpoints:
            try:
                sock.sendto(data, (host, port))
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser(description="VDLINK Python webcam transmitter")
    parser.add_argument("--camera", default="0")
    parser.add_argument("--profile", default=None)
    parser.add_argument("--dest", action="append", default=[])
    parser.add_argument("--broadcast", action="store_true")
    parser.add_argument("--broadcast-address", default=None)
    parser.add_argument("--port", type=int, default=1234)
    parser.add_argument("--bitrate", type=int, default=0)
    parser.add_argument("--gop", type=int, default=0)
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    destinations = split_destinations(args.dest)
    try:
        if not args.broadcast and not destinations:
            default_dest = config.resolve_credential("", "RX_HOST")
            if default_dest:
                destinations = [default_dest]
        destinations = [config.resolve_endpoint(value) for value in destinations]
        if args.broadcast_address is None:
            args.broadcast_address = (
                config.resolve_credential("", "BROADCAST_ADDRESS")
                or "255.255.255.255"
            )
        elif not str(args.broadcast_address).strip():
            parser.error("--broadcast-address must not be empty")
        else:
            args.broadcast_address = config.resolve_credential(
                args.broadcast_address
            )
    except config.CredentialError as exc:
        parser.error(str(exc))
    if not args.broadcast_address:
        parser.error("--broadcast-address must not be empty")
    if args.broadcast and destinations:
        parser.error("--broadcast and --dest cannot be used together")
    if not args.broadcast and not destinations:
        parser.error("--dest is required, or use --broadcast")
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port; expected a number from 1 to 65535.")

    endpoints = []
    if not args.broadcast:
        try:
            endpoints = [parse_endpoint(value, args.port) for value in destinations]
        except ValueError as exc:
            parser.error(str(exc))

    try:
        plan = build_plan(args)
    except (config.ConfigError, ValueError) as exc:
        parser.error(str(exc))

    width = plan["width"]
    height = plan["height"]
    fps = plan["fps"]
    bitrate_kbps = plan["bitrate_kbps"]
    gop = plan["gop"]
    camera = plan["camera"]
    destination_count = 1 if args.broadcast else len(endpoints)
    if bitrate_kbps * destination_count > 24000:
        print(
            "Warning: total bitrate exceeds 24 Mbps; expect packet loss.",
            file=sys.stderr,
        )

    if args.dry_run:
        if args.broadcast:
            output = (
                f"mpegts udp://{args.broadcast_address}:{args.port}"
                "?pkt_size=1316&broadcast=1"
            )
        elif len(endpoints) == 1:
            host, port = endpoints[0]
            output = f"mpegts udp://{host}:{port}?pkt_size=1316"
        else:
            specs = [
                f"[f=mpegts]udp://{host}:{port}?pkt_size=1316"
                for host, port in endpoints
            ]
            output = "tee " + "|".join(specs)
        print(
            f"camera={camera} profile={plan['profile_name']} "
            f"capture={plan['capture_width']}x{plan['capture_height']} "
            f"output={width}x{height}@{fps} "
            f"bitrate={bitrate_kbps}kbps gop={gop} {output}"
        )
        return 0

    try:
        input_container, _capture_size = open_camera(camera, plan)
    except Exception as exc:
        print(f"Gagal membuka kamera '{camera}': {exc}", file=sys.stderr)
        return 2

    relay_sock = None
    relay_thread = None
    relay_stop = None
    if args.broadcast:
        output_url = (
            f"udp://{args.broadcast_address}:{args.port}"
            "?pkt_size=1316&broadcast=1"
        )
    elif len(endpoints) == 1:
        host, port = endpoints[0]
        output_url = f"udp://{host}:{port}?pkt_size=1316"
    else:
        relay_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        relay_sock.bind(("127.0.0.1", 0))
        relay_sock.settimeout(0.2)
        relay_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        relay_port = relay_sock.getsockname()[1]
        relay_stop = threading.Event()
        relay_thread = threading.Thread(
            target=relay_loop,
            args=(relay_sock, endpoints, relay_stop),
            daemon=True,
        )
        relay_thread.start()
        output_url = f"udp://127.0.0.1:{relay_port}?pkt_size=1316"

    output_container = None
    stream = None
    frames = 0
    last_status = time.monotonic()
    status_frames = 0
    status_bits = 0

    try:
        output_container = av.open(output_url, mode="w", format="mpegts")
        stream = output_container.add_stream(
            "libx264",
            rate=fps,
            width=width,
            height=height,
            options={
                "preset": "veryfast",
                "tune": "zerolatency",
                "b": f"{bitrate_kbps}k",
                "maxrate": f"{bitrate_kbps}k",
                "bufsize": f"{max(bitrate_kbps // 3, 1)}k",
                "g": str(gop),
                "sc_threshold": "0",
                "bf": "0",
            },
        )
        stream.pix_fmt = "yuv420p"
        stream.time_base = Fraction(1, fps)

        for frame in input_container.decode(video=0):
            rgb = frame.to_ndarray(format="rgb24")
            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            if bgr.shape[1] != width or bgr.shape[0] != height:
                bgr = cv2.resize(bgr, (width, height), interpolation=cv2.INTER_LINEAR)

            av_frame = av.VideoFrame.from_ndarray(bgr, format="bgr24")
            av_frame.pts = frames
            av_frame.time_base = Fraction(1, fps)
            for packet in stream.encode(av_frame):
                packet_bytes = getattr(packet, "size", 0)
                status_bits += packet_bytes * 8
                output_container.mux(packet)

            frames += 1
            status_frames += 1
            if args.gui:
                cv2.imshow("VDLINK TX", bgr)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

            now = time.monotonic()
            if now - last_status >= 1.0:
                elapsed = now - last_status
                measured_fps = status_frames / elapsed
                kbps = status_bits / elapsed / 1000.0
                print(f"fps={measured_fps:.1f} kbps={kbps:.1f} frame={frames}")
                last_status = now
                status_frames = 0
                status_bits = 0
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"Gagal menjalankan TX: {exc}", file=sys.stderr)
        return 2
    finally:
        if output_container is not None:
            try:
                if stream is not None:
                    for packet in stream.encode(None):
                        output_container.mux(packet)
            except Exception:
                pass
            output_container.close()
        if relay_stop is not None:
            relay_stop.set()
            relay_sock.close()
            relay_thread.join(timeout=1)
        input_container.close()
        if args.gui:
            cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
