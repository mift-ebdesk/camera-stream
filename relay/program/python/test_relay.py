import socket
import subprocess
import sys
import unittest
from pathlib import Path

import relay


def free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class RelayTests(unittest.TestCase):
    def test_mpegts_datagram_validation(self) -> None:
        packet = b"".join(b"\x47" + bytes(187) for _ in range(7))
        self.assertTrue(relay.is_mpegts_datagram(packet))
        self.assertFalse(relay.is_mpegts_datagram(b"not MPEG-TS"))

    def test_unicast_forwards_valid_datagram_unchanged(self) -> None:
        listen_port = free_udp_port()
        output_port = free_udp_port()
        while output_port == listen_port:
            output_port = free_udp_port()

        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        receiver.bind(("127.0.0.1", output_port))
        receiver.settimeout(3)

        script = Path(__file__).with_name("relay.py")
        process = subprocess.Popen(
            [
                sys.executable,
                str(script),
                "--bind",
                "127.0.0.1",
                "--listen-port",
                str(listen_port),
                "--source",
                "127.0.0.1",
                "--dest",
                f"127.0.0.1:{output_port}",
                "--duration",
                "1.5",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            self.assertIsNotNone(process.stdout)
            startup = process.stdout.readline()
            self.assertIn("input=udp://127.0.0.1", startup)

            payload = b"".join(b"\x47" + bytes(187) for _ in range(7))
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                sender.sendto(b"not MPEG-TS", ("127.0.0.1", listen_port))
                sender.sendto(payload, ("127.0.0.1", listen_port))

            forwarded, _ = receiver.recvfrom(2048)
            self.assertEqual(forwarded, payload)

            output, _ = process.communicate(timeout=4)
            self.assertEqual(process.returncode, 0, output)
            self.assertIn("out=1", output)
            self.assertIn("invalid_ts=1", output)
        finally:
            receiver.close()
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=3)


if __name__ == "__main__":
    unittest.main()
