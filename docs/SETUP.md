# SETUP — device & link bring-up

Prepare a device and the radio link for camera-stream: environment install,
static IP + firewall, and the radio hardware.

See also: [GUIDES.md](GUIDES.md) (recipes) · [CONTRACT.md](CONTRACT.md)
(ports) · [cli.md](CLI.md) (`doctor`).

## 1. Install — one-command environment setup

```sh
scripts/install.sh             # Linux / Jetson
scripts\install.cmd            # Windows (wraps install.ps1)
scripts\install.cmd -WhatIf    # preview the fix plan, change nothing
```

Thin bootstrap, no virtual environment (by design):

1. Finds Python (>= 3.10; Jetson needs JetPack 6 — JetPack 5 ships 3.8).
2. `pip install --user -e .` the camstream package (tiny, pure Python).
3. Runs **`camstream doctor --fix`** — installs the missing system packages
   (ffmpeg, GStreamer + PyGObject, v4l-utils) with your confirmation, then
   re-verifies everything.

PEP 668 (Ubuntu 23+/Debian 12): if the system Python refuses `pip install
--user`, the script stops and explains the `pipx` / `--break-system-packages`
options — it never silently modifies the system Python.

On Windows the ffmpeg engine is the realistic path: this installer does not
install GStreamer/PyGObject, and `--engine auto` falls back to ffmpeg.

## 2. Static IP — `setup-ip`

Configures the host's Ethernet adapter for the radio link: static IP, no
gateway/DNS, optional firewall rules, optional DHCP restore.

| Task | Windows | Linux |
|---|---|---|
| Preview | `setup-ip.cmd --what-if --ip TX_HOST` | `setup-ip.sh --what-if --adapter <name> --ip TX_HOST` |
| Apply + firewall | `setup-ip.cmd --ip TX_HOST -Firewall` | `setup-ip.sh --adapter <name> --ip TX_HOST --firewall` |
| Restore DHCP | `setup-ip.cmd --restore` | `setup-ip.sh --restore` |

- Addresses come from `config/local.env` (keys `TX_HOST`, `RX_HOST`, `MASK`,
  `BROADCAST_ADDRESS` — copy `config/local.env.example`) or literal
  `--ip`/`-Ip` values.
- The PowerShell version backs up the previous IPv4 configuration to
  `setup-ip.backup.json` (git-ignored) before changing anything.
- Firewall rule names: `VDLINK UDP 1234`, `VDLINK ICMP Echo`; profile Any.
- Wi-Fi can stay active for internet while the static IP is on the radio
  adapter, as long as the subnets do not overlap.

Jetson note: the default multicast route may point to the Wi-Fi interface —
camstream sources must set `iface` explicitly (e.g. `iface = "enP8p1s0"`).
Optionally make routing-level defaults correct too:
`sudo ip route add 230.0.0.0/8 dev <iface>` (temporary, until reboot).

## 3. Firewall

| Service | Protocol | Port | Direction | Notes |
|---|---|---|---|---|
| Ping | ICMPv4 Echo (type 8) | - | inbound | basic check; opened by `setup-ip --firewall` |
| Video | UDP | `1234` | inbound | media base port; also default for speedtest and udpcheck |
| Control channel | TCP | `1236` | inbound **on the TX** | RX connects to the TX; also `camstream status --tx-host` |
| Extra media ports | UDP | `1235`, `1236`, ... | inbound | port map: one per extra source (`media_base + index`) |
| Speedtest alongside video | UDP | `9200` | inbound | move speedtest here when video uses 1234 |
| Multi-peer speedtest | UDP | `9201`, `9202`, ... | inbound | one port per RX |
| Module web UI | TCP/HTTP | `80` | outbound | laptop → module IP only |

Rules:

```powershell
New-NetFirewallRule -DisplayName "VDLINK UDP 1234" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol UDP -LocalPort 1234 -RemoteAddress "<SUBNET>" -Profile Any
New-NetFirewallRule -DisplayName "VDLINK TCP 1236" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol TCP -LocalPort 1236 -RemoteAddress "<SUBNET>" -Profile Any
```

Linux: `sudo ufw allow 1234/udp`, `sudo ufw allow 1236/tcp` (TX only),
`sudo ufw allow proto icmp from <SUBNET>`.

Rules:

- One UDP port serves one receiver per host; broadcast uses the same ports
  and the RX binds `0.0.0.0` (profile Any covers Private/Public).
- `setup-ip --firewall` opens UDP 1234 + ICMP only — 1236/9200/9201+ are
  manual.
- `setup-ip --restore` removes the `VDLINK` group **and** returns the
  adapter to DHCP.
- `Test-NetConnection` tests TCP only — never conclude UDP is closed from it.

Real UDP check: `camstream udpcheck send --dest RX_HOST --mbps 8 --seconds 5`
on TX and `camstream udpcheck recv --port 1234` on RX — loss must be 0.00%.

## 4. Radio link hardware (VDLINK COFDM 30 km, VSK030)

### Checklist

| Item | Quantity | Notes |
|---|---|---|
| Air Unit module (TX) | 1 | VSK030 |
| Ground Unit module (RX) | 1 | VSK030 |
| 2 dBi antenna | 2 | Air Unit, with L-connector and feed cable |
| 10 dBi antenna | 2 | Ground Unit, with tripod and feed cable |
| J30 tail cable | 2 | included per module |
| 4-pin to RJ45 cable | 2 | included per module |
| 24 V 1 A adapter | 2 | 0.6 A / 15 W maximum |
| Host with Ethernet port | 2 | USB-to-LAN adapter allowed |

### Wiring and power (per module)

1. Fit both antennas **before** applying power.
2. J30 tail cable → module; 4-pin end → RJ45 cable → host Ethernet port.
3. 24 V adapter → VCC and GND.

J30 pins: 14–19 VCC (24 V) · 28–29 ETH_TX± · 30–31 ETH_RX± · 32–37 GND.

Warnings: never power without antennas; above 94 °C chip temperature the
module restarts; aim antennas at each other; for bench tests use minimum TX
power and several meters of separation.

### IP addressing

All devices share one subnet, no gateway/DNS on the radio adapter. Values
come from `config/local.env`:

| Device | IP |
|---|---|
| TX module | `<TX_MODULE_IP>` |
| RX module | `<RX_MODULE_IP>` |
| TX host | `<TX_HOST>` |
| RX host | `<RX_HOST>` |

Both modules ship with the same default IP — configure one module at a time.

### Module configuration

One module powered and connected at a time:

1. Set the host Ethernet IP to the module subnet.
2. Open `http://<TX_MODULE_IP>`, log in (default password unverified).
3. Apply the steps below, Save, power off, then configure the other module.

**Air Unit (TX)**: record every **RF Setting** value; reduce TX power to the
minimum for bench tests if available; Save.

**Ground Unit (RX)**: check the module IP in **Basic Setting** — if it
equals `<TX_MODULE_IP>`, change it to `<RX_MODULE_IP>`; set every **RF
Setting** value to match the Air Unit (Mesh ID, Work Mode, Frequency
Switching Speed, Channel Bandwidth — if 5 MHz avoid high-bitrate profiles
such as `max` — Frequency List); leave **Transmit Setting** at defaults and
save.

Notes: `Pilot Frequency` mode may need complementary TX/RX settings
(unverified); in `Smart` mode use **Spectral Scan** to pick a clean
frequency; after both modules are configured, confirm both appear in
**Network Topology**.

### Verification

Connect both hosts through the module pair, set host IPs per the table,
then from the TX host: `ping <RX_HOST>`. Replies confirm the modules bridge
traffic end to end. After that: `camstream udpcheck` for real UDP, then a
loopback-free stream test per [ROLES.md](ROLES.md) TX/RX.

### Hardware troubleshooting

| Symptom | Common cause | Solution |
|---|---|---|
| Module web UI does not open | host IP not on the module subnet | set host IP to `<TX_HOST>`, ping `<TX_MODULE_IP>` |
| Both modules unreachable | duplicate module IP | configure one at a time; set RX module to `<RX_MODULE_IP>` |
| Ping gets no reply | wiring, power, or RF mismatch | check cables, power, antennas, RF values on both modules |
| Missing from Network Topology | RF settings differ or antennas missing | match RF settings; verify both antennas |
| Module restarts repeatedly | chip temperature above 94 °C | airflow, less TX power, antenna separation |
| Ethernet link does not come up | adapter power saving | disable Energy Efficient Ethernet / Ultra Low Power Mode |
