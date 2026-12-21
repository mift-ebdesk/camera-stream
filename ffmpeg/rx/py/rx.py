import argparse
import importlib.util
import os
import signal
import sys
import time
from pathlib import Path

import av
import cv2


RX_DIR = Path(__file__).resolve().parents[1]
MODULE_ROOT = RX_DIR.parents[1]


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


def resolve_record_dir():
    value = os.environ.get("CAMERA_STREAMER_RECORD_DIR")
    if value:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = MODULE_ROOT / path
        return path.resolve()
    return (RX_DIR / "record").resolve()


def resolve_record_path(value):
    path = Path(value).expanduser()
    explicit = (
        path.is_absolute()
        or bool(path.drive)
        or value.startswith("~")
        or "/" in value
        or "\\" in value
    )
    if explicit:
        return str(path)
    record_dir = resolve_record_dir()
    record_dir.mkdir(parents=True, exist_ok=True)
    return str(record_dir / path.name)


def main():
    parser = argparse.ArgumentParser(description="VDLINK Python receiver")
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=1234)
    parser.add_argument("--record")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--probesize", type=int, default=32)
    parser.add_argument("--analyzeduration", type=int, default=0)
    args = parser.parse_args()
    try:
        args.bind = config.resolve_credential(args.bind)
    except config.CredentialError as exc:
        parser.error(str(exc))
    if not args.bind:
        parser.error("--bind must not be empty")
    if args.record:
        args.record = resolve_record_path(args.record)

    input_url = f"udp://{args.bind}:{args.port}?listen=1"
    input_container = av.open(
        input_url,
        mode="r",
        format="mpegts",
        options={
            "probesize": str(args.probesize),
            "analyzeduration": str(args.analyzeduration),
            "fflags": "nobuffer",
        },
    )

    output_container = None
    video_output_stream = None
    if args.record:
        output_container = av.open(
            args.record,
            mode="w",
            format="mp4",
            options={"movflags": "frag_keyframe+empty_moov+default_base_moof"},
        )
        video_output_stream = None

    packets = 0
    frames = 0
    bytes_received = 0
    last_status = time.monotonic()
    status_frames = 0
    status_bytes = 0
    window = "VDLINK RX"

    if not args.headless:
        cv2.namedWindow(window, cv2.WINDOW_NORMAL)
        if args.fullscreen:
            cv2.setWindowProperty(window, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    stopping = False

    def stop_handler(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop_handler)
    try:
        for packet in input_container.demux():
            if stopping:
                break
            packets += 1
            packet_size = getattr(packet, "size", 0)
            bytes_received += packet_size
            status_bytes += packet_size

            if packet.stream.type != "video":
                continue

            try:
                decoded_frames = packet.decode()
            except av.error.InvalidDataError:
                decoded_frames = []
            except av.error.Error:
                decoded_frames = []

            if args.record:
                if video_output_stream is None:
                    video_output_stream = output_container.add_stream_from_template(
                        packet.stream
                    )
                try:
                    packet.stream = video_output_stream
                    output_container.mux(packet)
                except Exception as exc:
                    print(f"Gagal menyimpan paket: {exc}", file=sys.stderr)

            for frame in decoded_frames:
                frames += 1
                status_frames += 1
                if args.headless:
                    now = time.monotonic()
                    if now - last_status >= 1.0:
                        elapsed = now - last_status
                        fps = status_frames / elapsed
                        kbps = status_bytes * 8.0 / elapsed / 1000.0
                        print(f"fps={fps:.1f} kbps={kbps:.1f} packets={packets} frame={frames}")
                        last_status = now
                        status_frames = 0
                        status_bytes = 0
                else:
                    rgb = frame.to_ndarray(format="rgb24")
                    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
                    now = time.monotonic()
                    elapsed = max(now - last_status, 0.001)
                    fps = status_frames / elapsed
                    kbps = status_bytes * 8.0 / elapsed / 1000.0
                    overlay = f"FPS {fps:.1f}  KBPS {kbps:.1f}"
                    cv2.putText(
                        bgr,
                        overlay,
                        (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        (0, 255, 0),
                        2,
                        cv2.LINE_AA,
                    )
                    cv2.imshow(window, bgr)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), 27):
                        stopping = True
                        break
                    if now - last_status >= 1.0:
                        last_status = now
                        status_frames = 0
                        status_bytes = 0
    except KeyboardInterrupt:
        pass
    finally:
        if output_container:
            try:
                output_container.close()
            except Exception:
                pass
        input_container.close()
        cv2.destroyAllWindows()

    print(
        f"summary packets={packets} bytes={bytes_received} frames={frames}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
