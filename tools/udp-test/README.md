# UDP test

## Purpose

Measures one-way UDP throughput and packet loss at a fixed rate without video encoding. Use it to check the link, firewall, and UDP path before running the camera stream.

## Prerequisites

- Windows: PowerShell 5.1, or Python 3.10+ for `udp-test.py`.
- Linux: Python 3.10+ for `udp-test.py`; the `udp-test.sh` wrapper has not yet been tested.
- The destination UDP port must be allowed by the receiver firewall (default `1234`).
- `templates/credential/ips.env` created from `templates/credential/ips.example.env`, or pass a literal IP to `--peer`.

## Usage

Start the receiver first, then the sender.

Windows PowerShell receiver:

```cmd
tools\udp-test\udp-test.cmd --mode recv --bind 0.0.0.0 --port 1234 --seconds 10
```

Windows PowerShell sender:

```cmd
tools\udp-test\udp-test.cmd --mode send --peer RX_HOST --port 1234 --mbps 8 --seconds 5
```

Python (Windows `py`, Linux `python3`):

```cmd
py tools\udp-test\udp-test.py --mode recv --bind 0.0.0.0 --seconds 5
py tools\udp-test\udp-test.py --mode send --peer 127.0.0.1 --seconds 3 --mbps 8
```

Linux (not yet tested):

```sh
./tools/udp-test/udp-test.sh --mode send --peer 127.0.0.1 --seconds 3 --mbps 8
```

Parameters:

| Parameter | Default | Meaning |
|---|---|---|
| `--mode` | `send` (ps1) / required (py) | `send` or `recv` |
| `--peer` | `RX_HOST` from credentials in `send` mode | Destination IP or credential key |
| `--bind` | `0.0.0.0` | Local receiver address |
| `--port` | `1234` | UDP port |
| `--mbps` | `8` | Target send rate in Mbps |
| `--seconds` | `15` | Test duration |
| `--payload` | `1316` | Total packet size in bytes, minimum 20 |

## Packet format

The header is 20 bytes, little-endian: magic `VDLT`, a `uint32` sequence number, a `uint64` send timestamp in milliseconds, and a `uint32` payload length. The rest of the packet is zero-filled to the requested payload size.

The receiver counts bytes, unique packets, and loss from the sequence range: `(max - min + 1 - unique) / (max - min + 1)`. It prints status once per second and a summary at the end.

## Verification

Run the receiver first, then the sender. Loopback example:

- Receiver `--seconds 5`, sender `--seconds 3 --mbps 8`.
- Receiver loss should be below 1 percent.
- The observed throughput should be close to the target rate.

## Troubleshooting

| Symptom | Solution |
|---|---|
| Receiver receives no packets | Check `--peer`, `--port`, the receiver firewall, and `--bind` |
| High loss | Lower `--mbps`, close heavy applications, and inspect the radio link |
| Missing `--peer` | Set the receiver IP in `send` mode |
| Foreign packets are ignored | Only packets with the `VDLT` magic are processed |

## Related documents

- [`../../docs/CONTRACT.md`](../../docs/CONTRACT.md)
- [`../speedtest/README.md`](../speedtest/README.md)
- [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md)
