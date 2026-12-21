import argparse
import importlib.util
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core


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

PING_INTERVAL = 0.5
RENDER_INTERVAL = 0.25
STATUS_INTERVAL = 1.0


def build_parser():
    parser = argparse.ArgumentParser(description="VDLINK throughput speedtest receiver")
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=core.DEFAULT_PORT)
    parser.add_argument("--duration", type=float, default=0.0, help="0 berarti tanpa batas")
    parser.add_argument("--reverse", dest="reverse", action="store_true", default=True)
    parser.add_argument("--no-reverse", dest="reverse", action="store_false")
    parser.add_argument("--plain", action="store_true")
    parser.add_argument("--no-color", action="store_true")
    return parser


def main():
    args = build_parser().parse_args()
    try:
        args.bind = config.resolve_credential(args.bind)
    except config.CredentialError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if not args.bind:
        print("--bind must not be empty", file=sys.stderr)
        return 2
    if not 1 <= args.port <= 65535:
        print("--port harus antara 1 dan 65535", file=sys.stderr)
        return 2
    if args.duration < 0:
        print("--duration tidak boleh negatif", file=sys.stderr)
        return 2

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind((args.bind, args.port))
    except OSError as exc:
        print(f"Gagal bind {args.bind}:{args.port}: {exc}", file=sys.stderr)
        return 2
    sock.settimeout(0.01)

    ui = core.Dashboard(plain=args.plain, use_color=not args.no_color)
    ui.start()

    start = time.perf_counter()
    loss = core.LossStats()
    jitter = core.JitterStats()
    ping = core.PingTracker()

    peer = None
    display_rate = 0.0
    window_loss_ppm = 0
    cumulative_loss_ppm = 0
    last_status = start
    last_bytes = 0
    last_render = 0.0
    last_ping = 0.0
    last_telemetry = start

    def build_lines():
        lines = [
            "VDLINK Speedtest - RX",
            f"Bind {args.bind}:{args.port}   Peer "
            + (f"{peer[0]}:{peer[1]}" if peer else "-"),
            "",
            f"RX terima     : {display_rate:6.2f} Mbps",
        ]
        loss_percent = window_loss_ppm / 10000.0
        code = "32" if loss_percent < 1.0 else ("33" if loss_percent < 5.0 else "31")
        loss_text = core.color(f"{loss_percent:.2f} %", code, ui.use_color)
        lines.append(
            f"Loss window   : {loss_text} (kumulatif {cumulative_loss_ppm / 10000.0:.2f} %)"
        )
        lines.append(f"Jitter        : {jitter.jitter_ms:.1f} ms")
        if ping.rtt.average() is not None:
            lines.append(
                "RTT min/avg/max: "
                f"{ping.rtt.minimum():.1f}/{ping.rtt.average():.1f}/{ping.rtt.maximum():.1f} ms "
                f"(est {ping.rtt.average() / 2.0:.1f} ms)"
            )
        elif args.reverse:
            lines.append("RTT            : menunggu pong")
        else:
            lines.append("RTT            : - (reverse mati)")
        lines.append(f"Paket         : {loss.packets}")
        if not ui.plain:
            lines.append("")
            lines.append("Mbps  " + core.sparkline(ui.history, 60))
        return lines

    running = True
    try:
        while running:
            try:
                data, address = sock.recvfrom(65535)
            except socket.timeout:
                data = None
            except (ConnectionResetError, OSError):
                data = None

            if data:
                info = core.parse_data(data)
                if info is not None:
                    sequence, timestamp_ms, _ = info
                    loss.update(sequence, len(data))
                    jitter.update(timestamp_ms, core.monotonic_ms())
                    peer = address
                else:
                    pong = core.parse_pong(data)
                    if pong is not None:
                        ping.on_pong(pong[0], pong[1])
                    else:
                        request = core.parse_ping(data)
                        if request is not None:
                            peer = address
                            try:
                                sock.sendto(
                                    core.build_pong(request[0], request[1]), address
                                )
                            except OSError:
                                pass

            now = time.perf_counter()

            if peer is not None and args.reverse and now - last_ping >= PING_INTERVAL:
                try:
                    sock.sendto(ping.build_next(), peer)
                except OSError:
                    pass
                last_ping = now

            if now - last_status >= STATUS_INTERVAL:
                delta_time = max(now - last_status, 0.001)
                display_rate = (
                    (loss.bytes - last_bytes) * 8.0 / delta_time / 1_000_000.0
                )
                last_bytes = loss.bytes
                last_status = now

                unique_window = loss.window_unique()
                window_loss_ppm = loss.window_loss_ppm(reset=True)
                cumulative_loss_ppm = loss.cumulative_loss_ppm()
                ui.push_rate(display_rate)

                if args.reverse and peer is not None:
                    window_ms = int((now - last_telemetry) * 1000.0)
                    last_telemetry = now
                    packet = core.build_telemetry(
                        window_ms,
                        loss.packets,
                        loss.bytes,
                        loss.max_sequence or 0,
                        unique_window,
                        window_loss_ppm,
                        cumulative_loss_ppm,
                        int(jitter.jitter_ms * 1000.0),
                    )
                    try:
                        sock.sendto(packet, peer)
                    except OSError:
                        pass

                if ui.plain:
                    ui.plain_line(build_lines())

            if now - last_render >= RENDER_INTERVAL:
                ui.draw(build_lines())
                last_render = now

            if args.duration > 0 and now - start >= args.duration:
                running = False
    except KeyboardInterrupt:
        pass
    finally:
        ui.stop()

    elapsed = max(time.perf_counter() - start, 0.001)
    average_mbps = loss.bytes * 8.0 / elapsed / 1_000_000.0
    print()
    print("Ringkasan RX")
    print(f"  durasi        : {elapsed:.1f} s")
    print(f"  paket diterima: {loss.packets}")
    print(f"  byte diterima : {loss.bytes}")
    print(f"  laju rata-rata: {average_mbps:.2f} Mbps")
    print(f"  loss kumulatif: {loss.cumulative_loss_ppm() / 10000.0:.2f} %")
    print(f"  jitter        : {jitter.jitter_ms:.1f} ms")
    if ping.rtt.average() is not None:
        print(
            "  RTT min/avg/max: "
            f"{ping.rtt.minimum():.1f}/{ping.rtt.average():.1f}/{ping.rtt.maximum():.1f} ms"
        )
    sock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
