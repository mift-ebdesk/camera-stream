# TX hardware setup

The TX laptop captures video from a webcam, encodes it as H.264, and sends it to the VDLINK TX module (Air Unit).

**Scope:** a Windows laptop is the primary target. Jetson is prepared but not yet tested.

## 1. Checklist

Hardware:

| Item | Quantity | Notes |
|---|---|---|
| VDLINK Air Unit module (VSK030) | 1 | TX unit |
| 2 dBi antenna | 2 | With L-connector and feed cable |
| J30 tail cable | 1 | Included in the kit |
| 4-pin to RJ45 cable | 1 | Included in the kit; connects J30 to the laptop LAN port |
| 24 V 1 A adapter | 1 | Module maximum 0.6 A / 15 W |
| Laptop with a LAN port | 1 | Or a USB-to-LAN adapter |
| Webcam | 1 or 2 | Built-in laptop camera and an external USB webcam |

Software (Windows):

| Software | Used for | Installation |
|---|---|---|
| FFmpeg | Command-line method | `winget install Gyan.FFmpeg` |
| Python 3.10+ with PyAV, OpenCV, and numpy | Python program method | See section 5 |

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
- For bench tests, reduce TX power to the minimum and keep several meters between the TX and RX antennas.

## 3. TX module configuration

1. Power on the module and wait about 10 seconds.
2. Set the TX laptop IP as described in section 4.
3. Open `http://192.168.1.1` in a browser and log in. This IP was confirmed on the unit in use. The default password has not been verified.
4. Open **RF Setting**:

| Setting | Action |
|---|---|
| Mesh ID | Record it. It must match the RX module |
| Work Mode | Select `Smart` or `Pilot Frequency`, then record it |
| Frequency Switching Speed | Leave at the default. It must match the RX module |
| Channel Bandwidth | Leave at the default and record it. If it is 5 MHz, avoid the `hq` profile |
| Frequency List | Leave at the default. It must match the RX module |

5. Open **Transmit Setting**. For bench tests, reduce TX power to the minimum if the option is available.
6. Click Save.
7. Copy every value to the matching table in `VLINK-RX.md`.

Notes:

- `Pilot Frequency` Work Mode uses different frequencies for transmit and receive. The two modules may need complementary settings. This has not been verified.
- In `Smart` mode, select a clean frequency with **Spectral Scan** when the environment is busy.

## 4. Laptop IP

All devices are on one subnet:

| Device | IP |
|---|---|
| TX module | `192.168.1.1` |
| RX module | `192.168.1.2` if its default is also `192.168.1.1` |
| TX laptop | `192.168.1.101` |
| RX laptop | `192.168.1.102` |

Windows, administrator rights required:

```
tools\setup\setup-ip.cmd --ip 192.168.1.101
```

Return to DHCP:

```
tools\setup\setup-ip.cmd --restore
```

Manual Windows method: open `ncpa.cpl`, right-click Ethernet, open Properties, then IPv4. Set the IP to `192.168.1.101`, the mask to `255.255.255.0`, and leave gateway and DNS empty.

Linux/Jetson, not yet tested:

```
sudo tools/setup/setup-ip.sh --ip 192.168.1.101 --adapter eth0
```

While the static IP is active, other wired networks on that port are not used. Internet access still works over Wi-Fi as long as the Wi-Fi subnet is not `192.168.1.x`.

For ping, port, and firewall checks, see [`../tools/firewall/FIREWALL.md`](../tools/firewall/FIREWALL.md).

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
sudo apt install ffmpeg python3-pip v4l-utils
python3 -m pip install -r tools/installer/requirements.txt
```

The stock Jetson FFmpeg does not include a hardware encoder. Use GStreamer for hardware encoding; an example is in [`../gstreamer/README.md`](../gstreamer/README.md).

## 6. Select a camera

List available cameras:

```
ffmpeg\tx\cli\tx.cmd --list
```

Select by index or name:

```
ffmpeg\tx\cli\tx.cmd --camera 0
ffmpeg\tx\cli\tx.cmd --camera "USB2.0 HD UVC WebCam"
```

A webcam cannot be used by two programs at the same time. Close other camera applications before sending. To see the command that would run without running it, add `--dry-run`.

## 7. Verification

1. **Loopback, without the radio modules.** In the first terminal:

   ```
   ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1 --camera 0
   ```

   In the second terminal:

   ```
   ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1
   ```

   The webcam video should appear in the RX window.

2. **IP link.** After both modules are powered and both laptops are connected:

   ```
   ping 192.168.1.102
   ```

3. **Throughput.** On the RX laptop, run `tools\udp-test\udp-test.cmd --mode recv`. On the TX laptop:

   ```
   tools\udp-test\udp-test.cmd --mode send --peer 192.168.1.102 --mbps 8
   ```

4. **Real video.** Run `rx.cmd` on RX, then `tx.cmd --camera 0` on TX.

### Multiple RX and broadcast

One TX can serve multiple RX units on the same subnet:

```
ffmpeg\tx\cli\tx.cmd --dest 192.168.1.102,192.168.1.103
ffmpeg\tx\cli\tx.cmd --broadcast --broadcast-address 192.168.1.255
```

- Multi-destination sends a unicast copy to each RX. Bitrate is calculated per stream, so 3 Mbps to two RX units uses about 6 Mbps of the 24 Mbps budget.
- Broadcast sends one stream to all RX units. TX uses the subnet broadcast address; PowerShell calculates it from the `Ethernet` adapter, or you can set `--broadcast-address` yourself.
- Do not combine `--broadcast` with `--dest`.
- Broadcast packet forwarding by the VDLINK mesh has not been verified. If RX does not receive the broadcast, use multi-destination unicast.
- The mesh engine supports up to 3 nodes; the planned GCS, drone, and dog setup uses three nodes. A fourth node is not supported.

## 8. Troubleshooting

| Symptom | Common cause | Solution |
|---|---|---|
| `ffmpeg` is not recognized | Not installed, or `PATH` was not reloaded | Run `winget install Gyan.FFmpeg`, then close and reopen the terminal |
| Camera is not found | Another application is using it, or the name is wrong | Close camera applications and check `--list` |
| Module web UI does not open | The laptop IP is not on the same subnet as the module | Check `ipconfig`, then `ping 192.168.1.1` |
| Internet stops working with a static IP | A gateway is set on the Ethernet adapter | Clear the gateway and DNS fields |
| Ethernet link does not come up | Adapter power saving | Disable Energy Efficient Ethernet and Ultra Low Power Mode in the adapter properties |
| Video stutters | Bitrate exceeds real throughput | Use the `lr` profile and measure with `udp-test` |
| Script is blocked | PowerShell execution policy | Run the `.cmd` file instead of the `.ps1` file |
