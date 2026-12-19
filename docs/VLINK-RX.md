# RX hardware setup

The RX laptop receives video packets from the VDLINK RX module (Ground Unit), decodes them, and displays or records them.

**Scope:** a Windows 10/11 laptop is the primary target. Jetson is prepared but not yet tested.

## 1. Checklist

Hardware:

| Item | Quantity | Notes |
|---|---|---|
| VDLINK Ground Unit module (VSK030) | 1 | RX unit |
| 10 dBi antenna | 2 | With tripod and feed cable |
| J30 tail cable | 1 | Included in the kit |
| 4-pin to RJ45 cable | 1 | Included in the kit; connects J30 to the laptop LAN port |
| 24 V 1 A adapter | 1 | Module maximum 0.6 A / 15 W |
| Laptop with a LAN port | 1 | Or a USB-to-LAN adapter |

Software (Windows):

| Software | Used for | Installation |
|---|---|---|
| FFmpeg | Command-line method | `winget install Gyan.FFmpeg` |
| Python 3.10+ with PyAV, OpenCV, and numpy | Python program method | See section 5 |

Project files: copy the entire `camera-streamer` project folder to the RX laptop, for example with a USB drive. RX uses the `ffmpeg/`, `tools/`, and `docs/` folders plus this document.

## 2. Wiring and power

1. Fit both antennas to the module before applying power.
2. Connect the J30 tail cable to the module connector.
3. Connect the 4-pin end to the 4-pin to RJ45 cable, then connect it to the laptop LAN port.
4. Connect 24 V from the adapter to the VCC and GND pins.

J30 pins used:

| Pin | Function |
|---|---|
| 14 to 19 | VCC, 24 V |
| 28 and 29 | ETH_TX+ and ETH_TX- |
| 30 and 31 | ETH_RX+ and ETH_RX- |
| 32 to 37 | GND |

Warnings:

- Do not power the module without antennas. Stacked antennas can also damage the chip.
- A chip temperature above 94 °C causes the module to restart automatically.
- Aim the antennas toward the TX module and avoid obstacles between them.

## 3. RX module configuration

1. Connect the RX laptop directly to the Ground Unit with the TX module powered off.
2. Set the RX laptop IP as described in section 4.
3. Open the module web UI in a browser.
4. In **Basic Setting**, check the module IP. If it is also `192.168.1.1`, change it to `192.168.1.2`. Both modules are on the same network, so duplicate IP addresses will conflict.
5. Open **RF Setting** and match the TX module:

| Setting | Action |
|---|---|
| Mesh ID | Same as the TX module |
| Work Mode | Same as the TX module |
| Frequency Switching Speed | Same as the TX module |
| Channel Bandwidth | Same as the TX module |
| Frequency List | Same as the TX module |

6. In **Transmit Setting**, leave the defaults.
7. Click Save.

When finished, power off the Ground Unit, connect the laptop to the TX module for the configuration in `VLINK-TX.md` if it has not been done yet, then power on both modules.

Notes:

- `Pilot Frequency` Work Mode uses different frequencies for transmit and receive. The two modules may need complementary settings. This has not been verified.
- In the **Network Topology** tab, the TX module should appear once both modules are connected.

## 4. Laptop IP and firewall

All devices are on one subnet:

| Device | IP |
|---|---|
| TX module | `192.168.1.1` |
| RX module | `192.168.1.2` if its default is also `192.168.1.1` |
| TX laptop | `192.168.1.101` |
| RX laptop | `192.168.1.102` |

Windows, administrator rights required. The `--firewall` option opens UDP 1234 and ping from the local subnet:

```
tools\setup\setup-ip.cmd --ip 192.168.1.102 --firewall
```

Return to DHCP and remove the firewall rules created by the script:

```
tools\setup\setup-ip.cmd --restore
```

Manual Windows firewall method: open Windows Defender Firewall with Advanced Security, select Inbound Rules, New Rule, Port, UDP, `1234`, Allow the connection.

For diagnosis, the 9200 rule, and repair commands, see [`../tools/firewall/FIREWALL.md`](../tools/firewall/FIREWALL.md).

Linux/Jetson, not yet tested:

```
sudo tools/setup/setup-ip.sh --ip 192.168.1.102 --adapter eth0 --firewall
```

If the RX laptop Wi-Fi also uses the `192.168.1.x` subnet, disable Wi-Fi while using VDLINK.

## 5. Software installation

### Windows

FFmpeg:

```
winget install Gyan.FFmpeg
```

Close and reopen the terminal, then check:

```
ffmpeg -version
```

Python libraries, only for the Python program method:

```
py -m pip install -r tools\installer\requirements.txt
```

They are installed into the system Python without a venv. Python 3.10 is the minimum. On Jetson with Python 3.10, use PyAV 17.0.0 or older.

### Jetson, not yet tested

```
sudo apt install ffmpeg python3-pip
python3 -m pip install -r tools/installer/requirements.txt
```

## 6. Verification

1. **IP link.** From the TX laptop:

   ```
   ping 192.168.1.102
   ```

2. **Throughput.** On the RX laptop, run `tools\udp-test\udp-test.cmd --mode recv`. On the TX laptop:

   ```
   tools\udp-test\udp-test.cmd --mode send --peer 192.168.1.102 --mbps 8
   ```

   The RX output shows received Mbps and the percentage of lost packets.

3. **Loopback on the RX laptop itself**, without modules. In the first terminal:

   ```
   ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1
   ```

   In the second terminal:

   ```
   ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1
   ```

4. **Real video.** Run `ffmpeg\rx\cli\rx.cmd` on RX, then `tx.cmd --camera 0` on TX.

### Broadcast and multiple TX

- To receive a broadcast stream, RX must listen on the correct local address: `rx.cmd --bind 0.0.0.0` (the default) is safer than `127.0.0.1`.
- One RX should receive only one source on a given port. If there are multiple TX units, use a different port for each TX or run a relay.
- Multiple RX instances on one laptop (loopback tests) must also use different ports.
- TX broadcast uses the subnet broadcast address, for example `192.168.1.255`. Broadcast forwarding by the VDLINK mesh has not been verified; if it fails, use multi-destination unicast from TX.

## 7. Troubleshooting

| Symptom | Common cause | Solution |
|---|---|---|
| `ping` gets no reply | RX firewall blocks ping, or the IP is on a different subnet | Run `tools\setup\setup-ip.cmd --firewall` and check `ipconfig` on both laptops |
| Ping replies, but no video arrives | RX firewall blocks UDP 1234 | Run `tools\setup\setup-ip.cmd --firewall` |
| No packets at all | TX is not running, or the modules are not connected | Check that `tx.cmd` is running and inspect the Network Topology tab |
| Video appears long after TX starts | Initial stream analysis is too large | Use the default `--probesize 32 --analyzeduration 0` |
| Image is broken or has artifacts | Packet loss on the link | Use the `lr` profile on TX and check antenna placement |
| Delay is more than 2 seconds | Late frames are accumulating | Make sure `--framedrop` is active and the port is correct |
| Script is blocked | PowerShell execution policy | Run the `.cmd` file instead of the `.ps1` file |
