import argparse
import json
import os
import socket
import sys
import time
from pathlib import Path

from camstream.config.loader import CamStreamEnv

from . import core

PING_INTERVAL = 0.5
RENDER_INTERVAL = 0.25
STATUS_INTERVAL = 1.0
DEFAULT_BROADCAST = "255.255.255.255"


class Peer:
    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.address = (host, port)
        self.ping = core.PingTracker()
        self.rtt = core.RttStats()
        self.sent_packets = 0
        self.sent_bytes = 0
        self.rx_rate = 0.0
        self.last_rx_bytes = None
        self.last_rx_time = None
        self.last_telemetry = None
        self.loss_window_ppm = 0
        self.loss_cumulative_ppm = 0
        self.jitter_us = 0
        self.packets_rx = 0

    def key(self):
        return (self.host, self.port)

    def fresh(self, now, max_age):
        return self.last_telemetry is not None and now - self.last_telemetry <= max_age


def build_parser():
    parser = argparse.ArgumentParser(description="camera-stream throughput speedtest transmitter")
    parser.add_argument(
        "--peer",
        action="append",
        default=[],
        help="IP[:PORT] laptop RX; dapat diulang atau dipisah koma",
    )
    parser.add_argument("--broadcast", action="store_true")
    parser.add_argument("--broadcast-address", default=None)
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=core.DEFAULT_PORT)
    parser.add_argument("--payload", type=int, default=core.DEFAULT_PAYLOAD)
    parser.add_argument("--mode", choices=("speedtest", "monitor"), default="speedtest")
    parser.add_argument("--rate", type=float, default=8.0, help="Mbps tetap untuk mode monitor")
    parser.add_argument("--rate-mode", choices=("aggregate", "per-peer"), default="aggregate")
    parser.add_argument("--auto-policy", choices=("auto", "single", "worst", "avg"), default="auto")
    parser.add_argument("--duration", type=float, default=0.0, help="0 berarti tanpa batas")
    parser.add_argument("--start-mbps", type=float, default=1.0)
    parser.add_argument("--step-mbps", type=float, default=1.0)
    parser.add_argument("--max-mbps", type=float, default=24.0)
    parser.add_argument("--step-seconds", type=float, default=1.0)
    parser.add_argument("--sustain-seconds", type=float, default=8.0)
    parser.add_argument("--loss-threshold", type=float, default=2.0)
    parser.add_argument("--reverse", dest="reverse", action="store_true", default=True)
    parser.add_argument("--no-reverse", dest="reverse", action="store_false")
    parser.add_argument("--plain", action="store_true")
    parser.add_argument("--no-color", action="store_true")
    parser.add_argument(
        "--result-dir",
        default=None,
        help="write the JSON summary here (default: $CAMSTREAM_RESULT_DIR or ./results)",
    )
    return parser


def _write_result(summary: dict) -> None:
    from camstream.config.loader import result_dir

    directory = result_dir()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = directory / f"speedtest-{stamp}.json"
        path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"  hasil tersimpan: {path}")
    except OSError as exc:
        print(f"  hasil: gagal menulis ({exc})", file=sys.stderr)


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.result_dir:
        os.environ["CAMSTREAM_RESULT_DIR"] = str(
            Path(args.result_dir).expanduser().resolve()
        )
    env = CamStreamEnv()
    args.bind = env.resolve(args.bind)[0]
    if not args.bind:
        print("--bind must not be empty", file=sys.stderr)
        return 2
    peer_values = core.split_values(args.peer)
    if not args.broadcast and not peer_values:
        default_peer = env.resolve(None, "RX_HOST")[0]
        if default_peer:
            peer_values = [default_peer]
    if not args.broadcast:
        peer_values = [
            env.values.get(value, value) for value in peer_values
        ]  # credential key or literal IP[:PORT]
    if args.broadcast_address is None:
        args.broadcast_address = (
            env.resolve(None, "BROADCAST_ADDRESS")[0] or DEFAULT_BROADCAST
        )
    elif not str(args.broadcast_address).strip():
        print("--broadcast-address must not be empty", file=sys.stderr)
        return 2
    else:
        args.broadcast_address = env.resolve(args.broadcast_address)[0]
    if not args.broadcast_address:
        print("--broadcast-address must not be empty", file=sys.stderr)
        return 2
    if args.payload < core.DATA_HEADER.size or args.payload > 65507:
        print("--payload harus antara 20 dan 65507 byte", file=sys.stderr)
        return 2
    if not 1 <= args.port <= 65535:
        print("--port harus antara 1 dan 65535", file=sys.stderr)
        return 2
    if args.duration < 0:
        print("--duration tidak boleh negatif", file=sys.stderr)
        return 2
    if args.start_mbps <= 0 or args.step_mbps <= 0 or args.max_mbps <= 0:
        print("--start-mbps, --step-mbps, dan --max-mbps harus lebih dari 0", file=sys.stderr)
        return 2
    if args.max_mbps < args.start_mbps:
        print("--max-mbps tidak boleh lebih kecil dari --start-mbps", file=sys.stderr)
        return 2
    if args.step_seconds <= 0 or args.sustain_seconds < 0:
        print("--step-seconds harus lebih dari 0 dan --sustain-seconds tidak negatif", file=sys.stderr)
        return 2
    if args.mode == "monitor" and args.rate <= 0:
        print("--rate harus lebih dari 0 pada mode monitor", file=sys.stderr)
        return 2
    if args.loss_threshold < 0:
        print("--loss-threshold tidak boleh negatif", file=sys.stderr)
        return 2
    if args.broadcast and peer_values:
        print("--broadcast dan --peer tidak boleh dipakai bersamaan", file=sys.stderr)
        return 2
    if not args.broadcast and not peer_values:
        print("--peer wajib diisi, atau gunakan --broadcast", file=sys.stderr)
        return 2

    try:
        broadcast_ip = socket.gethostbyname(args.broadcast_address)
    except socket.gaierror as exc:
        print(f"Tidak bisa menyelesaikan alamat siaran '{args.broadcast_address}': {exc}", file=sys.stderr)
        return 2
    broadcast_dest = (broadcast_ip, args.port)

    order = []
    peers = {}
    if not args.broadcast:
        seen = set()
        for value in peer_values:
            try:
                host_text, port = core.parse_endpoint(value, args.port)
                peer_ip = socket.gethostbyname(host_text)
            except (ValueError, socket.gaierror) as exc:
                print(f"Peer tidak valid '{value}': {exc}", file=sys.stderr)
                return 2
            key = (peer_ip, port)
            if key in seen:
                continue
            seen.add(key)
            peer = Peer(peer_ip, port)
            peers[key] = peer
            order.append(peer)

    if args.auto_policy == "auto":
        policy = "single" if len(order) == 1 and not args.broadcast else "worst"
    else:
        policy = args.auto_policy
    if policy == "single" and (args.broadcast or len(order) > 1):
        print("Peringatan: auto-policy single hanya membaca peer pertama.", file=sys.stderr)

    logical_peers = 1 if args.broadcast else max(len(order), 1)
    max_target = args.start_mbps if args.mode == "speedtest" else args.rate
    warning_target = args.max_mbps if args.mode == "speedtest" else args.rate
    if not args.broadcast and args.rate_mode == "per-peer" and warning_target * logical_peers > 24000:
        print("Peringatan: total bitrate per-peer melebihi 24 Mbps; hasil bisa loss.", file=sys.stderr)
    if not args.broadcast and args.rate_mode == "aggregate" and warning_target > 24000:
        print("Peringatan: target agregat melebihi 24 Mbps; hasil bisa loss.", file=sys.stderr)
    if args.broadcast and args.rate_mode == "per-peer":
        print("Peringatan: pada siaran, target per-peer sama dengan total siaran.", file=sys.stderr)

    def per_peer_rate(target):
        if args.broadcast:
            return target
        if args.rate_mode == "per-peer":
            return target
        return target / logical_peers

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.bind((args.bind, 0))
    except OSError as exc:
        print(f"Gagal bind {args.bind}: {exc}", file=sys.stderr)
        return 2
    sock.setblocking(False)

    packet = bytearray(args.payload)
    ui = core.Dashboard(plain=args.plain, use_color=not args.no_color)
    ui.start()

    start = time.perf_counter()
    sequence = 0
    logical_sent = 0
    sent_packets = 0
    sent_bytes = 0
    target_mbps = max_target
    pacer = core.Pacer(args.payload, per_peer_rate(target_mbps))
    broadcast_ping = core.PingTracker()

    phase = "latency" if args.mode == "speedtest" else "monitor"
    phase_started = start
    last_good_mbps = None
    peak_mbps = 0.0

    display_rate = 0.0
    last_status = start
    last_rate_packets = 0
    last_render = 0.0
    last_ping = 0.0
    any_telemetry = False

    send_phases = ("ramp", "sustain", "monitor")

    def visible_peers():
        if args.broadcast:
            return list(peers.values())
        return list(order)

    def peer_for_source(address, create=False):
        key = (address[0], address[1])
        peer = peers.get(key)
        if peer is not None:
            return peer
        if not create:
            return None
        peer = Peer(address[0], address[1])
        peers[key] = peer
        return peer

    def update_peer(peer, info, arrival):
        if peer.last_rx_time is not None and peer.last_rx_bytes is not None:
            delta_bytes = info["bytes"] - peer.last_rx_bytes
            delta_time = arrival - peer.last_rx_time
            if delta_bytes < 0:
                delta_bytes = 0
            if delta_time > 0:
                peer.rx_rate = delta_bytes * 8.0 / delta_time / 1_000_000.0
        peer.last_rx_bytes = info["bytes"]
        peer.last_rx_time = arrival
        peer.last_telemetry = arrival
        peer.loss_window_ppm = info["loss_window_ppm"]
        peer.loss_cumulative_ppm = info["loss_cumulative_ppm"]
        peer.jitter_us = info["jitter_us"]
        peer.packets_rx = info["packets"]

    def target_total():
        if args.broadcast:
            return target_mbps
        if args.rate_mode == "per-peer":
            return target_mbps * len(order)
        return target_mbps

    def policy_loss(now):
        max_age = max(1.5, args.step_seconds + 0.5)
        if args.broadcast:
            candidates = [p for p in peers.values() if p.fresh(now, max_age)]
        elif policy == "single":
            candidates = [order[0]] if order[0].fresh(now, max_age) else []
        else:
            candidates = [p for p in order if p.fresh(now, max_age)]
            if len(candidates) != len(order):
                return None
        if not candidates:
            return None
        losses = [p.loss_window_ppm / 10000.0 for p in candidates]
        if policy == "worst":
            return max(losses)
        if policy == "avg":
            return sum(losses) / len(losses)
        return losses[0]

    def policy_label():
        return {
            "single": "peer pertama",
            "worst": "peer terburuk",
            "avg": "rata-rata peer",
        }.get(policy, policy)

    def phase_label():
        if phase == "latency":
            return "Latensi"
        if phase == "ramp":
            return f"Ramp {target_mbps:.2f} Mbps"
        if phase == "sustain":
            return f"Sustain {target_mbps:.2f} Mbps (puncak {peak_mbps:.2f})"
        if phase == "monitor":
            return f"Monitor {target_mbps:.2f} Mbps"
        return "Selesai"

    def rate_scope():
        if args.broadcast:
            return "siaran"
        if args.rate_mode == "per-peer":
            return "per peer"
        return "total"

    def build_lines():
        destination = (
            f"Broadcast {broadcast_dest[0]}:{args.port}"
            if args.broadcast
            else ", ".join(f"{p.host}:{p.port}" for p in order)
        )
        lines = [
            "camera-stream Speedtest - TX",
            f"Tujuan {destination}   Mode {args.mode}   Fase {phase_label()}",
            f"Rate {args.rate_mode} ({rate_scope()})   Auto {policy_label()}",
            "",
            f"TX kirim      : {display_rate:6.2f} Mbps (target {target_mbps:5.2f} {rate_scope()})",
        ]
        if not args.broadcast and len(order) > 1:
            lines.append(f"Total target  : {target_total():6.2f} Mbps")
        peers_now = visible_peers()
        if not args.reverse:
            lines.append("RX peer       : telemetri dimatikan (--no-reverse)")
        elif not peers_now:
            lines.append("RX peer       : menunggu telemetri")
        else:
            max_age = max(1.5, args.step_seconds + 0.5)
            for peer in peers_now:
                label = f"RX {peer.host}:{peer.port}"
                if peer.last_telemetry is None:
                    lines.append(f"{label:<24}: menunggu telemetri")
                    continue
                stale = not peer.fresh(time.perf_counter(), max_age)
                state = " (basi)" if stale else ""
                loss_percent = peer.loss_window_ppm / 10000.0
                code = "32" if loss_percent < 1.0 else ("33" if loss_percent < 5.0 else "31")
                loss_text = core.color(f"{loss_percent:.2f} %", code, ui.use_color)
                rtt_text = "-"
                if peer.rtt.average() is not None:
                    rtt_text = f"{peer.rtt.average():.1f} ms"
                lines.append(
                    f"{label:<24}: {peer.rx_rate:6.2f} Mbps  loss {loss_text}  "
                    f"jitter {peer.jitter_us / 1000.0:.1f} ms  RTT {rtt_text}{state}"
                )
        lines.append(f"Paket TX      : {sent_packets} kiriman / {logical_sent} logis")
        if not ui.plain:
            lines.append("")
            lines.append("Mbps  " + core.sparkline(ui.history, 60))
        return lines

    running = True
    completed = False
    try:
        while running:
            now = time.perf_counter()

            while True:
                try:
                    data, address = sock.recvfrom(65535)
                except BlockingIOError:
                    break
                except (ConnectionResetError, OSError):
                    break
                info = core.parse_telemetry(data)
                if info is not None:
                    if not args.reverse:
                        continue
                    arrival = time.perf_counter()
                    peer = peer_for_source(address, create=args.broadcast)
                    if peer is not None:
                        update_peer(peer, info, arrival)
                        any_telemetry = True
                    continue
                pong = core.parse_pong(data)
                if pong is not None:
                    if not args.reverse:
                        continue
                    if args.broadcast:
                        peer = peer_for_source(address, create=True)
                        broadcast_ping.on_pong(pong[0], pong[1])
                    else:
                        peer = peer_for_source(address, create=False)
                        if peer is not None:
                            peer.ping.on_pong(pong[0], pong[1])
                    if peer is not None:
                        rtt_ms = (core.now_us() - pong[1]) / 1000.0
                        if rtt_ms >= 0:
                            peer.rtt.add(rtt_ms)
                    continue
                request = core.parse_ping(data)
                if request is not None:
                    if not args.reverse:
                        continue
                    try:
                        sock.sendto(core.build_pong(request[0], request[1]), address)
                    except OSError:
                        pass

            if phase in send_phases:
                burst = 0
                while burst < 64 and pacer.due(time.perf_counter()):
                    timestamp_ms = core.now_ms()
                    core.pack_data_into(packet, sequence, timestamp_ms)
                    if args.broadcast:
                        try:
                            sock.sendto(packet, broadcast_dest)
                            sent_packets += 1
                            sent_bytes += len(packet)
                        except OSError:
                            pass
                    else:
                        for peer in order:
                            try:
                                sock.sendto(packet, peer.address)
                                peer.sent_packets += 1
                                peer.sent_bytes += len(packet)
                                sent_packets += 1
                                sent_bytes += len(packet)
                            except OSError:
                                pass
                    sequence = (sequence + 1) & 0xFFFFFFFF
                    logical_sent += 1
                    pacer.advance()
                    burst += 1

            if args.reverse and now - last_ping >= PING_INTERVAL:
                if args.broadcast:
                    try:
                        sock.sendto(broadcast_ping.build_next(), broadcast_dest)
                    except OSError:
                        pass
                else:
                    for peer in order:
                        try:
                            sock.sendto(peer.ping.build_next(), peer.address)
                        except OSError:
                            pass
                last_ping = now

            if phase == "latency":
                ready = now - phase_started >= 3.0
                if not ready:
                    if args.broadcast:
                        ready = any(p.rtt.samples for p in peers.values())
                    else:
                        ready = all(len(p.rtt.samples) >= 5 for p in order)
                if ready:
                    phase = "ramp"
                    target_mbps = args.start_mbps
                    pacer.set_rate(per_peer_rate(target_mbps))
                    last_good_mbps = None
                    peak_mbps = 0.0
                    phase_started = now
            elif phase == "ramp":
                if now - phase_started >= args.step_seconds:
                    loss_percent = policy_loss(now)
                    at_max = target_mbps >= args.max_mbps - 1e-9
                    if loss_percent is None:
                        phase_started = now
                    elif loss_percent > args.loss_threshold:
                        peak_mbps = last_good_mbps or max(
                            args.start_mbps, target_mbps - args.step_mbps
                        )
                        peak_mbps = max(peak_mbps, args.start_mbps)
                        phase = "sustain"
                        target_mbps = max(0.5, peak_mbps * 0.8)
                        pacer.set_rate(per_peer_rate(target_mbps))
                        phase_started = now
                    else:
                        last_good_mbps = target_mbps
                        if at_max:
                            peak_mbps = target_mbps
                            phase = "sustain"
                            target_mbps = max(0.5, peak_mbps * 0.8)
                            pacer.set_rate(per_peer_rate(target_mbps))
                            phase_started = now
                        else:
                            target_mbps = min(target_mbps + args.step_mbps, args.max_mbps)
                            pacer.set_rate(per_peer_rate(target_mbps))
                            phase_started = now
            elif phase == "sustain":
                if now - phase_started >= args.sustain_seconds:
                    phase = "done"
                    completed = True
                    running = False

            if args.duration > 0 and now - start >= args.duration:
                running = False

            if now - last_status >= STATUS_INTERVAL:
                delta_time = now - last_status
                display_rate = (
                    (sent_packets - last_rate_packets) * args.payload * 8.0
                    / delta_time
                    / 1_000_000.0
                )
                last_rate_packets = sent_packets
                last_status = now
                ui.push_rate(display_rate)
                if ui.plain:
                    ui.plain_line(build_lines())

            if now - last_render >= RENDER_INTERVAL:
                ui.draw(build_lines())
                last_render = now

            if phase in send_phases:
                wait = pacer.time_to_next(time.perf_counter())
                if wait > 0.003:
                    time.sleep(min(wait - 0.002, 0.01))
                else:
                    time.sleep(0)
            else:
                time.sleep(0.005)
    except KeyboardInterrupt:
        pass
    finally:
        ui.stop()

    elapsed = max(time.perf_counter() - start, 0.001)
    average_mbps = sent_bytes * 8.0 / elapsed / 1_000_000.0
    print()
    print("Ringkasan TX")
    print(f"  durasi        : {elapsed:.1f} s")
    print(f"  paket terkirim: {sent_packets} kiriman / {logical_sent} logis")
    print(f"  byte terkirim : {sent_bytes}")
    print(f"  laju rata-rata: {average_mbps:.2f} Mbps (total)")
    if not args.broadcast and len(order) > 1:
        print(f"  target total  : {target_total():.2f} Mbps")

    visible = visible_peers()
    if visible:
        print("  per peer      :")
        for peer in visible:
            if peer.last_telemetry is None:
                print(f"    {peer.host}:{peer.port}  belum ada telemetri")
                continue
            print(
                f"    {peer.host}:{peer.port}  RX {peer.rx_rate:.2f} Mbps  "
                f"loss {peer.loss_window_ppm / 10000.0:.2f} % "
                f"(kum {peer.loss_cumulative_ppm / 10000.0:.2f} %)  "
                f"jitter {peer.jitter_us / 1000.0:.1f} ms"
            )
    else:
        print("  per peer      : belum ada peer terdeteksi")

    if args.mode == "speedtest":
        print(f"  puncak stabil : {peak_mbps:.2f} Mbps ({rate_scope()})")
        print(f"  target sustain: {target_mbps:.2f} Mbps ({rate_scope()})")
        if not completed:
            print("  catatan       : uji dihentikan sebelum selesai")
        if not args.reverse:
            print("  catatan       : telemetri dimatikan, evaluasi loss dilewati")
        elif not any_telemetry:
            print("  catatan       : telemetri tidak diterima, evaluasi loss dilewati")

        per_peer_capacity = peak_mbps
        total_capacity = peak_mbps
        if not args.broadcast and len(order) > 1:
            if args.rate_mode == "aggregate":
                per_peer_capacity = peak_mbps / len(order)
                total_capacity = peak_mbps
            else:
                per_peer_capacity = peak_mbps
                total_capacity = peak_mbps * len(order)
        if peak_mbps > 0 and (args.reverse and any_telemetry):
            if per_peer_capacity >= 8.0:
                verdict = "layak untuk profil max (8 Mbps) per peer"
            elif per_peer_capacity >= 3.0:
                verdict = "layak untuk profil hd (3 Mbps) per peer"
            elif per_peer_capacity >= 1.0:
                verdict = "layak untuk profil lr (1 Mbps) per peer"
            else:
                verdict = "throughput sangat rendah"
            print(f"  kapasitas peer: {per_peer_capacity:.2f} Mbps")
            print(f"  kapasitas total: {total_capacity:.2f} Mbps")
        else:
            verdict = "tidak dapat dievaluasi tanpa telemetri"
        print(f"  verdict       : {verdict}")
    else:
        if not any_telemetry:
            print("  catatan       : telemetri tidak diterima")

    summary = {
        "tool": "speedtest",
        "mode": args.mode,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "broadcast": args.broadcast,
        "peers": [f"{p.host}:{p.port}" for p in visible_peers()],
        "duration_s": round(elapsed, 2),
        "packets_sent": sent_packets,
        "logical_packets_sent": logical_sent,
        "bytes_sent": sent_bytes,
        "average_mbps": round(average_mbps, 2),
    }
    if args.mode == "speedtest":
        summary["peak_mbps"] = round(peak_mbps, 2)
        summary["target_mbps"] = round(target_mbps, 2)
        summary["completed"] = completed
        summary["verdict"] = verdict
    _write_result(summary)

    sock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
