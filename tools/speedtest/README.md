# VDLINK speedtest

A throughput test and live monitor for a VDLINK COFDM link. It measures send and receive rates, packet loss, jitter, and RTT, then renders moving text graphs in the terminal. It uses only the Python standard library, so no extra packages are required.

## Purpose

- Measure how many Mbps actually pass over the VDLINK link, not just the requested bitrate.
- Find the highest stable rate with low loss through the automatic ramp phase.
- Monitor performance in real time in monitor mode.
- Show the same metrics on both sides: TX sees the send rate, RX sees the receive rate, and both see loss, jitter, and RTT.

## Prerequisites

| Item | Requirement |
|---|---|
| Python | 3.10 or newer |
| Libraries | None; standard library only (`socket`, `struct`, `argparse`, `time`) |
| Media | Ethernet RJ45 to the VDLINK module; serial/RS232 is not used |
| IP addresses | TX `<TX_HOST>`, RX `<RX_HOST>`, one subnet `<SUBNET>` (values from `templates/credential/ips.env`) |
| Credentials | `templates/credential/ips.env` created from `templates/credential/ips.example.env`; options accept keys such as `RX_HOST` or a literal IP |
| Firewall | RX must allow inbound UDP on the test port (default `1234`; see [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md)) |

`--port` is a UDP port number, not a media selection. The IP address identifies the host and the port identifies the process. The VDLINK module is transparent at Layer 2, so IP and UDP packets pass through unchanged over Ethernet. Serial is not used because it is not an IP path and runs at only about 0.1 Mbps.

## Quick start

1. Configure both host IP addresses and connect the modules as described in [`../../docs/VDLINK.md`](../../docs/VDLINK.md).
2. On RX, make sure UDP 1234 is allowed. The easiest method is to run once as administrator:

   ```cmd
   tools\setup\setup-ip.cmd --ip RX_HOST --firewall
   ```

   This creates the `VDLINK` firewall group for UDP 1234 and ICMP from `<SUBNET>`. To leave the IP unchanged, add a manual rule:

   ```cmd
   netsh advfirewall firewall add rule name="VDLINK Speedtest" dir=in action=allow protocol=UDP localport=1234
   ```

   See [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md) for diagnosis and repair.

3. Start RX first:

   ```cmd
   tools\speedtest\cli-launcher\rx.cmd --port 1234
   ```

4. Start TX:

   ```cmd
   tools\speedtest\cli-launcher\tx.cmd --peer RX_HOST --port 1234
   ```

Press Ctrl+C to stop either side cleanly and print the summary.

### Loopback on one laptop

```cmd
tools\speedtest\cli-launcher\rx.cmd --bind 127.0.0.1 --port 1234
tools\speedtest\cli-launcher\tx.cmd --peer 127.0.0.1 --port 1234
```

## Common scenarios

### Test while video is running

Port `1234` is the default for both video and speedtest. A single UDP port cannot be used by two receivers at the same time on one RX laptop.

- **Pure capacity test:** run speedtest without video on the default port `1234`.
- **Test while sending video:** leave video on `1234` and move speedtest to `9200` on both sides. Open UDP 9200 on the RX firewall first (see [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md)).

  ```cmd
  tools\speedtest\cli-launcher\rx.cmd --port 9200
  tools\speedtest\cli-launcher\tx.cmd --peer RX_HOST --port 9200
  ```

- **This is not a pure capacity result.** The 24 Mbps radio budget is shared, loss can rise, and camera encoding on TX can affect pacing. Compare it with a standalone speedtest to understand the impact.
- Do not run the video receiver and the speedtest receiver on the same port of the same RX laptop.

### Multiple receivers and broadcast

One TX can test several RX units:

```cmd
tools\speedtest\cli-launcher\rx.cmd --bind 0.0.0.0 --port 9201
tools\speedtest\cli-launcher\rx.cmd --bind 0.0.0.0 --port 9202
tools\speedtest\cli-launcher\tx.cmd --peer RX_HOST:9201,RELAY_HOST:9202
```

Rules:

- **Aggregate:** `--rate` and the ramp target are the total for all peers. TX splits the rate as `target / number of peers` per send.
- **Per-peer:** the target applies to each peer. Total radio usage is `target x number of peers`; TX warns when it exceeds 24 Mbps.
- **Auto worst** (default for multiple peers): the ramp stops when the peer with the worst loss crosses `--loss-threshold`. All configured peers must send fresh telemetry; if one is missing, TX holds the rate instead of guessing.
- **Auto single/average:** `single` reads only the first peer; `avg` averages loss over peers with fresh telemetry. These are explicit choices, not the default.
- **Broadcast:** `--broadcast --broadcast-address BROADCAST_ADDRESS` sends one packet stream. TX discovers peers from telemetry and pongs. Broadcast does not multiply bitrate; `per-peer` on broadcast is equivalent to the broadcast total.

Telemetry and RTT are tracked per source address. For multiple RX instances on one loopback laptop, use different ports (`9201`, `9202`, ...) because one port can only be used by one receiver.

## Modes

| Mode | Usage | Behavior |
|---|---|---|
| `speedtest` (default) | `--mode speedtest` | Latency check (ping up to 3 seconds), stepwise bitrate ramp until loss crosses the threshold, sustain at 80% of peak, then summary and verdict |
| `monitor` | `--mode monitor --rate 8` | Send at a fixed rate without a ramp; live graph until Ctrl+C |

## Architecture

```
tools/speedtest/
├── core.py                 # packet headers, statistics, pacer, terminal renderer
├── tx.py                   # sender: automatic speedtest + monitor
├── rx.py                   # receiver: loss/jitter metrics, sends telemetry
├── cli-launcher/
│   ├── tx.cmd              # Windows TX launcher
│   ├── rx.cmd              # Windows RX launcher
│   ├── tx.sh               # Linux TX launcher (not yet tested)
│   └── rx.sh               # Linux RX launcher (not yet tested)
└── result/                 # default result output directory
```

`result/` is the default output directory for generated result files; override it with `CAMERA_STREAMER_RESULT_DIR` (a relative path is resolved from the module root).

TX sends data packets in one direction. RX calculates metrics and sends small return telemetry (about one packet per second) plus replies to pings, so TX can also display RX's receive rate and measure RTT.

One TX can send to several RX units. Each RX still uses one port and one data source; TX tracks telemetry from each RX separately. Broadcast mode sends one stream to the subnet broadcast address, and TX discovers peers from incoming telemetry and pongs.

## Protocol

All packets are UDP and little-endian.

| Packet | Magic | Direction | Content |
|---|---|---|---|
| Data | `VDLT` | TX to RX | sequence number, send timestamp in ms, payload length, zero payload |
| Ping | `VDLP` | both ways | sequence number, send timestamp |
| Pong | `VDLQ` | both ways | sequence number, reflected timestamp |
| Telemetry | `VDLR` | RX to TX | packet count, bytes, window/cumulative loss, jitter |

- Window loss: `(max - min + 1 - unique) / (max - min + 1)` per interval.
- Cumulative loss: `(max - start + 1 - received) / (max - start + 1)`.
- Jitter: RFC 3550 style, from the difference between TX timestamps and RX arrival time.
- RTT: difference between pong arrival time and the ping timestamp. Ping/pong is symmetric, so RX can display RTT too.
- Replies go to the source address of the incoming packet, so no fixed return port is required.

## TX parameters

| Parameter | Default | Meaning |
|---|---|---|
| `--peer` | `RX_HOST` from credentials when omitted; required unless `--broadcast` | `IP[:PORT]` or credential key; repeat the option or separate with commas for multiple RX units |
| `--broadcast` | - | Broadcast to the subnet; cannot be combined with `--peer` |
| `--broadcast-address` | `BROADCAST_ADDRESS` from credentials; `255.255.255.255` fallback | Broadcast address as a credential key or literal IP; the subnet broadcast address is recommended over `255.255.255.255` |
| `--bind` | `0.0.0.0` | Local socket address |
| `--port` | `1234` | UDP destination port |
| `--payload` | `1316` | Total packet size in bytes, including the 20-byte header |
| `--mode` | `speedtest` | `speedtest` or `monitor` |
| `--rate` | `8` | Fixed rate in Mbps for monitor mode |
| `--rate-mode` | `aggregate` | `aggregate` (total target) or `per-peer` (target for each peer) |
| `--auto-policy` | `auto` | `auto`, `single`, `worst`, or `avg`; `auto` selects `single` for one peer and `worst` for multiple peers or broadcast |
| `--duration` | `0` | Time limit in seconds; `0` means until Ctrl+C or completion |
| `--start-mbps` | `1` | Starting rate for the ramp phase |
| `--step-mbps` | `1` | Increase per ramp step |
| `--max-mbps` | `24` | Upper ramp limit, matching module throughput |
| `--step-seconds` | `1` | Duration of each ramp step |
| `--sustain-seconds` | `8` | Duration of the sustain phase |
| `--loss-threshold` | `2` | Loss percentage considered the stability limit |
| `--reverse` / `--no-reverse` | `--reverse` | RX telemetry back to TX and pings from RX |
| `--plain` | - | No screen animation; one line per second |
| `--no-color` | - | No ANSI colors |

## RX parameters

| Parameter | Default | Meaning |
|---|---|---|
| `--bind` | `0.0.0.0` | Local address to listen on; `127.0.0.1` for loopback |
| `--port` | `1234` | UDP port |
| `--duration` | `0` | Time limit in seconds; `0` means until Ctrl+C |
| `--reverse` / `--no-reverse` | `--reverse` | Send telemetry and pings back to TX |
| `--plain` | - | No screen animation; one line per second |
| `--no-color` | - | No ANSI colors |

With `--no-reverse`, RX still answers TX pings so TX can measure RTT, but RX does not send telemetry and does not measure RTT itself.

## Display

When the terminal supports ANSI, the screen refreshes four times per second with `▁▂▃▄▅▆▇█` sparkline graphs. When output is redirected to a file or is not interactive, the program automatically uses plain mode.

Use `--plain` on terminals that do not support ANSI or Unicode. Use `--no-color` to keep animation without ANSI colors.

## Latency

- **RTT** is measured by ping/pong and covers the round trip through the link.
- **Jitter** is the variation in delay between packets.
- **Estimated one-way latency = RTT / 2**, marked `est`. This is an estimate, not true one-way delay. Measuring true one-way delay requires synchronized clocks on both laptops; without them, the result is biased.

## Verification

1. Run a loopback test on one laptop with the default port `1234`:

   ```cmd
   tools\speedtest\cli-launcher\rx.cmd --bind 127.0.0.1 --port 1234 --plain
   tools\speedtest\cli-launcher\tx.cmd --peer 127.0.0.1 --port 1234 --mode monitor --rate 8 --duration 8 --plain
   ```

   TX and RX should show matching rates, near-zero loss, jitter, and RTT.

2. Repeat with `--port 9200` on both sides to confirm that the alternate port works.
3. Run an automatic speedtest with `--max-mbps 24`; confirm that the ramp, sustain, and summary complete.
4. Test `--no-reverse`; confirm that TX reports that no telemetry is available.
5. With two RX instances on different ports, confirm that TX tracks each peer and that aggregate/per-peer rate modes behave as described.

## Troubleshooting

| Symptom | Common cause | Solution |
|---|---|---|
| TX sends, RX receives nothing | RX firewall blocks UDP | Open UDP 1234 on RX (see [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md)), or change `--port` on both sides |
| TX's RX receive rate is empty | Telemetry is not arriving, or `--no-reverse` is active | Make sure RX runs with reverse enabled and the return path is not blocked |
| High loss on loopback | Another process is using heavy CPU, or the payload is too large | Close heavy applications and use the default `--payload` |
| Ramp stops too early | Loss threshold is too strict | Increase `--loss-threshold` or `--step-seconds` |
| Graph is garbled or characters are broken | Terminal does not support ANSI/Unicode | Use `--plain` |
| RTT is empty on RX | RX was started with `--no-reverse` | Enable `--reverse` so RX also measures RTT |
| Port conflict | Another application uses `1234`, such as video | Move speedtest to `--port 9200` on both sides and open UDP 9200 on RX |
| Negative or strange loss | Sequence numbers jumped because TX restarted | Restart both sides together |

## Limitations

- Measures one-way test data; return traffic is only small telemetry. True two-way testing (separate upload/download) is not implemented.
- The ramp depends on telemetry. With no fresh telemetry, TX holds the rate and does not guess capacity.
- The verdict is based on a loss threshold and does not guarantee video quality.
- RX does not merge multiple TX sources on one port. For three TX units to one RX, use a different port per TX or add a relay.
- Broadcast depends on the module forwarding broadcast packets. This behavior has not been verified on a VDLINK mesh; if it fails, use multi-peer unicast.
- Rate accuracy depends on OS scheduling. The target rate is calculated cumulatively to remain accurate even with send jitter.

## Related documents

- [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md): firewall diagnosis and port handling
- [`../udp-test/README.md`](../udp-test/README.md): one-way UDP test without a GUI, using the same `VDLT` header format
- [`../../docs/VDLINK.md`](../../docs/VDLINK.md): hardware setup and module preparation
- [`../../README.md`](../../README.md): project overview and entry point
