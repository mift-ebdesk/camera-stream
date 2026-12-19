import argparse
import socket
import subprocess
import sys
import threading
import time
from fractions import Fraction

import av
import cv2
import numpy as np
import os
import shutil


PROFILES = {
    "lowlatency": (1280, 720, 3000),
    "hq": (1920, 1080, 8000),
    "lr": (640, 360, 1000),
}

CAPTURE_SIZES = {
    "lowlatency": ((1280, 720), (640, 480)),
    "hq": ((1920, 1080), (1280, 720), (640, 480)),
    "lr": ((640, 480), (1280, 720)),
}


def list_cameras():
    ffmpeg = "ffmpeg"
    package_root = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages")
    if not shutil.which(ffmpeg) and os.path.isdir(package_root):
        for root, dirs, files in os.walk(package_root):
            if "ffmpeg.exe" in files and "Gyan.FFmpeg" in root:
                ffmpeg = os.path.join(root, "ffmpeg.exe")
                break
    command = [ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]
    try:
        result = subprocess.run(command, capture_output=True, text=True)
    except FileNotFoundError:
        print("FFmpeg CLI tidak ditemukan. Gunakan --camera dengan nama perangkat langsung.")
        return []
    output = result.stderr
    cameras = []
    import re
    for match in re.finditer(r'"([^"]+)"\s+\(video\)', output):
        cameras.append(match.group(1))
    if not cameras:
        print("Tidak ada kamera DSHOW terdeteksi.")
    else:
        for index, camera in enumerate(cameras):
            print(f"{index}: {camera}")
    return cameras


def camera_name(value, cameras):
    if value.isdigit():
        index = int(value)
        if 0 <= index < len(cameras):
            return cameras[index]
        if not cameras:
            return value
        raise ValueError(f"Indeks kamera '{value}' tidak ditemukan.")
    return value


def build_plan(args, cameras):
    width, height, profile_bitrate = PROFILES[args.profile]
    bitrate_kbps = args.bitrate if args.bitrate > 0 else profile_bitrate
    gop = args.gop if args.gop > 0 else 30
    camera = camera_name(args.camera, cameras)
    return width, height, bitrate_kbps, gop, camera


def open_camera(camera, profile):
    last_error = None
    for capture_width, capture_height in CAPTURE_SIZES[profile]:
        try:
            input_container = av.open(
                f"video={camera}",
                format="dshow",
                options={
                    "framerate": "30",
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
        if not port_text.isdigit():
            raise ValueError(f"Port tujuan tidak valid: '{value}'.")
        port = int(port_text)
    if not host:
        raise ValueError(f"Alamat tujuan tidak valid: '{value}'.")
    if not 1 <= port <= 65535:
        raise ValueError(f"Port tujuan tidak valid: {port}.")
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
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--camera", default="0")
    parser.add_argument("--profile", choices=tuple(PROFILES), default="lowlatency")
    parser.add_argument("--dest", action="append", default=[])
    parser.add_argument("--broadcast", action="store_true")
    parser.add_argument("--broadcast-address", default="255.255.255.255")
    parser.add_argument("--port", type=int, default=1234)
    parser.add_argument("--bitrate", type=int, default=0)
    parser.add_argument("--gop", type=int, default=0)
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    cameras = list_cameras() if args.list or args.camera.isdigit() else []
    if args.list:
        return 0

    destinations = split_destinations(args.dest)
    if args.broadcast and destinations:
        parser.error("--broadcast dan --dest tidak boleh dipakai bersamaan")
    if not args.broadcast and not destinations:
        parser.error("--dest wajib diisi, atau gunakan --broadcast")
    if not args.broadcast_address:
        parser.error("--broadcast-address tidak boleh kosong")
    if not 1 <= args.port <= 65535:
        parser.error("--port harus antara 1 dan 65535")

    endpoints = []
    if not args.broadcast:
        try:
            endpoints = [parse_endpoint(value, args.port) for value in destinations]
        except ValueError as exc:
            parser.error(str(exc))

    width, height, bitrate_kbps, gop, camera = build_plan(args, cameras)
    if not args.broadcast and len(endpoints) > 1 and bitrate_kbps * len(endpoints) > 24000:
        print("Peringatan: total bitrate melebihi 24 Mbps; hasil bisa loss.", file=sys.stderr)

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
            f"camera={camera} profile={args.profile} {width}x{height}@30 "
            f"bitrate={bitrate_kbps}kbps gop={gop} {output}"
        )
        return 0

    try:
        input_container, capture_size = open_camera(camera, args.profile)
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
            rate=30,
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
        stream.time_base = Fraction(1, 30)

        for frame in input_container.decode(video=0):
            rgb = frame.to_ndarray(format="rgb24")
            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            if bgr.shape[1] != width or bgr.shape[0] != height:
                bgr = cv2.resize(bgr, (width, height), interpolation=cv2.INTER_LINEAR)

            av_frame = av.VideoFrame.from_ndarray(bgr, format="bgr24")
            av_frame.pts = frames
            av_frame.time_base = Fraction(1, 30)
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
                fps = status_frames / elapsed
                kbps = status_bits / elapsed / 1000.0
                print(f"fps={fps:.1f} kbps={kbps:.1f} frame={frames}")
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
