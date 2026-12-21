# UDP video relay

Relay forwards an MPEG-TS/UDP video stream from laptop A through laptop B to one or more destinations without decoding or re-encoding. The `--check` option displays a copy of the received stream on laptop B.

## Purpose

Support this application path:

```text
Laptop A (TX) -> Laptop B (relay; optional preview) -> Laptop C (RX)
```

Relay does not configure the mesh and does not guarantee that the VDLINK modules forward packets between nodes. Mesh forwarding and broadcast behavior must be tested on the hardware; start with unicast.

## Prerequisites

- Python 3.10 or newer; the basic relay uses only the standard library.
- Laptop B can receive UDP from laptop A and send UDP to the destinations.
- `ffplay` on `PATH`, only when using `--check`.
- Firewall B allows the inbound port and firewall C allows the destination port. `tools\setup\setup-ip.cmd --firewall` opens UDP 1234 only.
- `templates/credential/ips.env` created from `templates/credential/ips.example.env`. `--source` defaults to `TX_HOST` and `--dest` defaults to `RX_HOST`; a literal IP still works. Unicast destinations are restricted to private IPv4 or loopback addresses.

## Steps

The program is available as:

| Platform | Launcher | Direct program |
|---|---|---|
| Windows | `ffmpeg\relay\cli\rly.cmd`, `rly.ps1` | `ffmpeg\relay\py\rly.py` |
| Linux | `ffmpeg/relay/cli/rly.sh` | `ffmpeg/relay/py/rly.py` |

All launchers pass the same options to `rly.py`.

### A sends the stream to B

Configure TX A to send to laptop B's IP and the relay inbound port, default `1234`:

```cmd
ffmpeg\tx\cli\tx.cmd --dest RELAY_HOST:1234
```

### B forwards to C with unicast

```cmd
ffmpeg\relay\cli\rly.cmd --source TX_HOST --dest RX_HOST
```

B receives on UDP 1234 and forwards to UDP 1234 on C. RX C uses the same port:

```cmd
ffmpeg\rx\cli\rx.cmd --bind 0.0.0.0 --port 1234
```

To view the stream on B while forwarding it:

```cmd
ffmpeg\relay\cli\rly.cmd --source TX_HOST --dest RX_HOST --check
```

`--check` sends a local copy to port 1235 and opens `ffplay`. The preview port does not change the destination port on C.

### Broadcast from B (optional)

```cmd
ffmpeg\relay\cli\rly.cmd --source TX_HOST --broadcast --broadcast-address BROADCAST_ADDRESS
```

RX on the subnet listens on `0.0.0.0:1234`. Broadcast sending requires the correct subnet broadcast address; broadcast forwarding by the VDLINK mesh has not been verified.

### Two unicast destinations

```cmd
ffmpeg\relay\cli\rly.cmd --source TX_HOST --dest RX_HOST:1234 --dest <SECOND_RX_IP>:1234
ffmpeg\relay\cli\rly.cmd --source TX_HOST --dest RX_HOST,<SECOND_RX_IP>
```

### Python directly

```cmd
py ffmpeg\relay\py\rly.py --source TX_HOST --dest RX_HOST
```

```sh
python3 ffmpeg/relay/py/rly.py --source TX_HOST --dest RX_HOST
```

### Parameters

| Parameter | Default | Meaning |
|---|---|---|
| `--bind` | `0.0.0.0` | Local address for receiving the stream |
| `--listen-port` | `1234` | UDP inbound port from TX |
| `--source` | `TX_HOST` from credentials | IPv4 address or credential key of the allowed TX |
| `--dest` | `RX_HOST` from credentials unless `--broadcast` | Destination IP or credential key; repeat or separate with commas; `IP:PORT` is allowed |
| `--port` | `1234` | Output port when a destination does not include a port |
| `--broadcast` | Off | Forward to one broadcast address; mutually exclusive with `--dest` |
| `--broadcast-address` | `BROADCAST_ADDRESS` from credentials when `--broadcast` is used | IPv4 subnet broadcast address or credential key |
| `--check` | Off | Display a copy of the inbound stream with `ffplay` |
| `--preview-port` | `1235` | Loopback port for the local preview |
| `--duration` | `0` | Run time in seconds; `0` means until Ctrl+C |
| `--dry-run` | Off | Validate and print the plan without opening sockets |

Relay checks the source address and packet format; datagrams that are not MPEG-TS are rejected.

## Verification

1. Run a stream sender to loopback B on inbound port `1234`.
2. Run relay to another port, for example:

   ```cmd
   ffmpeg\relay\cli\rly.cmd --bind 127.0.0.1 --source 127.0.0.1 --dest 127.0.0.1:1236
   ```

3. Run headless RX on port `1236`:

   ```cmd
   ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1 --port 1236 --headless
   ```

   RX must show fps above zero and a continuously growing packet count.

4. Repeat with `--check` when a desktop and `ffplay` are available; confirm that preview B appears and destination RX still receives.
5. For a local broadcast test, use `--broadcast-address 127.255.255.255` and a local receiver. This does not prove broadcast forwarding through the radio mesh.

Python unit tests:

```cmd
py -m unittest discover -s ffmpeg\relay\py -p "test_*.py"
```

Relay prints the number of packets received, forwarded, rejected for source/payload, and the output rate. Stop with Ctrl+C. Tests must use an active TX stream, not `udp-test`, because relay forwards only MPEG-TS packets.

## Troubleshooting

| Symptom | Solution |
|---|---|
| `--source` is required or an argument is rejected | Set `TX_HOST` in `templates/credential/ips.env` or pass the TX IP to `--source` |
| No packets are forwarded | Match the TX IP with `--source`; make sure TX sends to `--listen-port` |
| Packets are received but rejected | Make sure the stream is MPEG-TS/UDP and the source matches |
| RX C receives no video | Check the destination IP/port, the RX firewall, and that RX listens on the output port |
| `ffplay` is not found or preview fails | Install FFmpeg or run without `--check` |
| Broadcast does not reach other nodes | Mesh broadcast has not been verified; use unicast |
| `Address already in use` | The inbound or preview port is in use; stop the old process or choose another port |
