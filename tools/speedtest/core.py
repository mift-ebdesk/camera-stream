import os
import re
import struct
import sys
import time
from collections import deque
from pathlib import Path

MAGIC_DATA = b"VDLT"
MAGIC_PING = b"VDLP"
MAGIC_PONG = b"VDLQ"
MAGIC_TELEMETRY = b"VDLR"

DATA_HEADER = struct.Struct("<4sIQI")
PING_HEADER = struct.Struct("<4sIQ")
PONG_HEADER = struct.Struct("<4sIQ")
TELEMETRY_HEADER = struct.Struct("<4sIIQIIIII")

DEFAULT_PORT = 1234
DEFAULT_PAYLOAD = 1316

BLOCKS = "\u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588"

SPEEDTEST_DIR = Path(__file__).resolve().parent
MODULE_ROOT = SPEEDTEST_DIR.parents[1]


def resolve_result_dir():
    value = os.environ.get("CAMERA_STREAMER_RESULT_DIR")
    if value:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = MODULE_ROOT / path
        return path.resolve()
    return (SPEEDTEST_DIR / "result").resolve()


def split_values(values):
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


def now_ms():
    return int(time.time() * 1000)


def now_us():
    return int(time.time() * 1_000_000)


def monotonic_ms():
    return int(time.monotonic() * 1000)


def pack_data_into(buffer, sequence, timestamp_ms):
    DATA_HEADER.pack_into(
        buffer, 0, MAGIC_DATA, sequence & 0xFFFFFFFF, timestamp_ms, len(buffer)
    )


def parse_data(packet):
    if len(packet) < DATA_HEADER.size:
        return None
    magic, sequence, timestamp_ms, payload_length = DATA_HEADER.unpack_from(packet)
    if magic != MAGIC_DATA:
        return None
    return sequence, timestamp_ms, payload_length


def build_ping(sequence, timestamp_ms):
    return PING_HEADER.pack(MAGIC_PING, sequence & 0xFFFFFFFF, timestamp_ms)


def parse_ping(packet):
    if len(packet) < PING_HEADER.size:
        return None
    magic, sequence, timestamp_ms = PING_HEADER.unpack_from(packet)
    if magic != MAGIC_PING:
        return None
    return sequence, timestamp_ms


def build_pong(sequence, echo_ms):
    return PONG_HEADER.pack(MAGIC_PONG, sequence & 0xFFFFFFFF, echo_ms)


def parse_pong(packet):
    if len(packet) < PONG_HEADER.size:
        return None
    magic, sequence, echo_ms = PONG_HEADER.unpack_from(packet)
    if magic != MAGIC_PONG:
        return None
    return sequence, echo_ms


def build_telemetry(
    window_ms,
    packets,
    total_bytes,
    max_sequence,
    window_unique,
    loss_window_ppm,
    loss_cumulative_ppm,
    jitter_us,
):
    return TELEMETRY_HEADER.pack(
        MAGIC_TELEMETRY,
        window_ms & 0xFFFFFFFF,
        packets & 0xFFFFFFFF,
        total_bytes & 0xFFFFFFFFFFFFFFFF,
        max_sequence & 0xFFFFFFFF,
        window_unique & 0xFFFFFFFF,
        loss_window_ppm & 0xFFFFFFFF,
        loss_cumulative_ppm & 0xFFFFFFFF,
        jitter_us & 0xFFFFFFFF,
    )


def parse_telemetry(packet):
    if len(packet) < TELEMETRY_HEADER.size:
        return None
    fields = TELEMETRY_HEADER.unpack_from(packet)
    if fields[0] != MAGIC_TELEMETRY:
        return None
    return {
        "window_ms": fields[1],
        "packets": fields[2],
        "bytes": fields[3],
        "max_sequence": fields[4],
        "window_unique": fields[5],
        "loss_window_ppm": fields[6],
        "loss_cumulative_ppm": fields[7],
        "jitter_us": fields[8],
    }


class LossStats:
    def __init__(self):
        self.packets = 0
        self.bytes = 0
        self.first_sequence = None
        self.max_sequence = None
        self.window_first = None
        self.window_max = None
        self.window_sequences = set()

    def update(self, sequence, size):
        self.packets += 1
        self.bytes += size
        if self.first_sequence is None or sequence < self.first_sequence:
            self.first_sequence = sequence
        if self.max_sequence is None or sequence > self.max_sequence:
            self.max_sequence = sequence
        if self.window_first is None or sequence < self.window_first:
            self.window_first = sequence
        if self.window_max is None or sequence > self.window_max:
            self.window_max = sequence
        self.window_sequences.add(sequence)

    def window_loss_ppm(self, reset=True):
        if self.window_first is None:
            ppm = 0
        else:
            expected = self.window_max - self.window_first + 1
            lost = expected - len(self.window_sequences)
            if lost < 0:
                lost = 0
            ppm = int(lost * 1_000_000 / expected) if expected > 0 else 0
        if reset:
            self.window_first = None
            self.window_max = None
            self.window_sequences.clear()
        return ppm

    def cumulative_loss_ppm(self):
        if self.first_sequence is None or self.max_sequence is None:
            return 0
        expected = self.max_sequence - self.first_sequence + 1
        if expected <= 0:
            return 0
        lost = expected - self.packets
        if lost < 0:
            lost = 0
        return int(lost * 1_000_000 / expected)

    def window_unique(self):
        return len(self.window_sequences)


class JitterStats:
    def __init__(self):
        self.jitter_ms = 0.0
        self.last_transit = None

    def update(self, send_ms, arrival_ms):
        transit = arrival_ms - send_ms
        if self.last_transit is None:
            self.last_transit = transit
            return
        difference = abs(transit - self.last_transit)
        self.jitter_ms += (difference - self.jitter_ms) / 16.0
        self.last_transit = transit

    def reset(self):
        self.last_transit = None


class RttStats:
    def __init__(self, size=32):
        self.samples = deque(maxlen=size)
        self.current = None

    def add(self, milliseconds):
        self.current = milliseconds
        self.samples.append(milliseconds)

    def minimum(self):
        return min(self.samples) if self.samples else None

    def maximum(self):
        return max(self.samples) if self.samples else None

    def average(self):
        return sum(self.samples) / len(self.samples) if self.samples else None


class PingTracker:
    def __init__(self):
        self.next_sequence = 0
        self.outstanding = {}
        self.sent = 0
        self.rtt = RttStats()

    def build_next(self):
        sequence = self.next_sequence & 0xFFFFFFFF
        self.next_sequence += 1
        timestamp_us = now_us()
        if len(self.outstanding) > 256:
            self.outstanding.pop(next(iter(self.outstanding)))
        self.outstanding[sequence] = timestamp_us
        self.sent += 1
        return build_ping(sequence, timestamp_us)

    def on_pong(self, sequence, echo_us):
        self.outstanding.pop(sequence, None)
        rtt = (now_us() - echo_us) / 1000.0
        if rtt >= 0:
            self.rtt.add(rtt)


class Pacer:
    def __init__(self, payload, mbps):
        self.payload = payload
        self.interval = 0.0
        self.next_time = time.perf_counter()
        self.set_rate(mbps)

    def set_rate(self, mbps):
        mbps = max(mbps, 0.001)
        self.interval = self.payload * 8.0 / (mbps * 1_000_000.0)
        self.next_time = time.perf_counter()

    def due(self, now):
        return now >= self.next_time

    def advance(self):
        self.next_time += self.interval
        now = time.perf_counter()
        if self.next_time < now - 0.05:
            self.next_time = now

    def time_to_next(self, now):
        return max(self.next_time - now, 0.0)


def color(text, code, enabled):
    if not enabled:
        return text
    return f"\x1b[{code}m{text}\x1b[0m"


def sparkline(values, width, vmax=None):
    if not values:
        return BLOCKS[0] * width
    values = list(values)[-width:]
    if vmax is None or vmax <= 0:
        vmax = max(values)
    if vmax <= 0:
        vmax = 1.0
    out = []
    for value in values:
        level = int(value / vmax * (len(BLOCKS) - 1) + 0.5)
        level = max(0, min(level, len(BLOCKS) - 1))
        out.append(BLOCKS[level])
    if len(out) < width:
        out = [BLOCKS[0]] * (width - len(out)) + out
    return "".join(out)


class Dashboard:
    def __init__(self, plain=False, use_color=True):
        self.plain = plain or not sys.stdout.isatty()
        self.use_color = use_color and not self.plain
        self.started = False
        self.history = deque(maxlen=180)
        try:
            sys.stdout.reconfigure(errors="replace")
        except Exception:
            pass

    def push_rate(self, mbps):
        self.history.append(mbps)

    def start(self):
        if self.started:
            return
        self.started = True
        if not self.plain:
            sys.stdout.write("\x1b[?25l\x1b[2J\x1b[H")
            sys.stdout.flush()

    def stop(self):
        if self.started and not self.plain:
            sys.stdout.write("\x1b[?25h\n")
            sys.stdout.flush()
        self.started = False

    def draw(self, lines):
        if self.plain:
            return
        body = "\x1b[H"
        for line in lines:
            body += line + "\x1b[K\n"
        body += "\x1b[J"
        sys.stdout.write(body)
        sys.stdout.flush()

    def plain_line(self, lines):
        text = " | ".join(part.strip() for part in lines if part.strip())
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
