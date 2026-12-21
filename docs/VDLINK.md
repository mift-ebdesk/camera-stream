# VDLINK-setup

Set up a VDLINK COFDM 30 km (VSK030) Air/Ground module pair to connect two IP devices over Ethernet. The devices can be laptops, PCs, Jetsons, or other companion computers. Software installation, streaming commands, and host firewall rules are outside this guide.

## Checklist

| Item | Quantity | Notes |
|---|---|---|
| Air Unit module (TX) | 1 | VSK030 |
| Ground Unit module (RX) | 1 | VSK030 |
| 2 dBi antenna | 2 | Air Unit, with L-connector and feed cable |
| 10 dBi antenna | 2 | Ground Unit, with tripod and feed cable |
| J30 tail cable | 2 | One per module, included in the kit |
| 4-pin to RJ45 cable | 2 | One per module, included in the kit |
| 24 V 1 A adapter | 2 | One per module; 0.6 A / 15 W maximum |
| Host device with Ethernet port | 2 | Laptop, PC, Jetson, or other companion computer; USB-to-LAN adapter allowed |

## Wiring and power

For each module:

1. Fit both antennas before applying power.
2. Connect the J30 tail cable to the module connector.
3. Connect the 4-pin end to the 4-pin to RJ45 cable, then connect it to the host Ethernet port.
4. Connect 24 V from the adapter to the VCC and GND pins.

J30 pins used:

| Pin | Function |
|---|---|
| 14 to 19 | VCC, 24 V |
| 28 and 29 | ETH_TX+ and ETH_TX- |
| 30 and 31 | ETH_RX+ and ETH_RX- |
| 32 to 37 | GND |

Warnings:

- Do not power the module without antennas. Stacked antennas can damage the chip.
- A chip temperature above 94 °C causes the module to restart automatically.
- Aim the antennas toward each other and avoid obstacles between them.
- For bench tests, reduce TX power to the minimum and keep several meters between the TX and RX antennas.

## IP addressing

All devices share one subnet and use no gateway or DNS on the VDLINK Ethernet adapter. The values below come from `templates/credential/ips.env`; copy `templates/credential/ips.example.env` to `templates/credential/ips.env` and fill in your addresses before using these examples.

| Device | IP |
|---|---|
| TX module | `<TX_MODULE_IP>` |
| RX module | `<RX_MODULE_IP>` |
| TX host | `<TX_HOST>` |
| RX host | `<RX_HOST>` |

Both modules ship with the same default IP, so configure one module at a time and set the module addresses to `<TX_MODULE_IP>` and `<RX_MODULE_IP>`.

For OS-specific static IP commands, see [`../tools/setup/README.md`](../tools/setup/README.md). While the static IP is active on that adapter, Wi-Fi can still provide internet access as long as its subnet does not overlap `<SUBNET>`.

## Module configuration

Configure modules one at a time with only one module powered and connected to the host.

1. Set the host Ethernet IP to match the module subnet.
2. Open `http://<TX_MODULE_IP>` in a browser and log in. The default password has not been verified.
3. Apply the role-specific steps below, click Save, and power off the module before configuring the other one.

### Air Unit (TX)

1. Open **RF Setting** and record every value.
2. In **Transmit Setting**, reduce TX power to the minimum for bench tests if available.
3. Save.

### Ground Unit (RX)

1. In **Basic Setting**, check the module IP. If it is also `<TX_MODULE_IP>`, change it to `<RX_MODULE_IP>`.
2. Open **RF Setting** and set every value to match the Air Unit:

| Setting | Action |
|---|---|
| Mesh ID | Same as the Air Unit |
| Work Mode | Same as the Air Unit |
| Frequency Switching Speed | Same as the Air Unit |
| Channel Bandwidth | Same as the Air Unit; if 5 MHz, avoid high-bitrate profiles such as `max` |
| Frequency List | Same as the Air Unit |

3. Leave **Transmit Setting** at the defaults and save.

Notes:

- `Pilot Frequency` Work Mode uses different frequencies for transmit and receive; the two modules may need complementary settings. This has not been verified.
- In `Smart` mode, use **Spectral Scan** to select a clean frequency when the environment is busy.
- After both modules are configured, power them on and confirm they appear in the **Network Topology** tab.

## Verification

Connect the TX host and RX host through the configured module pair, set both host IPs from the table above, then from the TX host run:

```
ping <RX_HOST>
```

Replies from the RX host confirm that both VDLINK modules are connected and bridging traffic end to end. If ping fails, recheck wiring, power, IP addresses, and matching RF settings on both modules.

## Troubleshooting

| Symptom | Common cause | Solution |
|---|---|---|
| Module web UI does not open | Host IP is not on the module subnet | Set the host IP to `<TX_HOST>`, then ping `<TX_MODULE_IP>` |
| Both modules unreachable on one network | Duplicate module IP | Configure one module at a time and set the RX module to `<RX_MODULE_IP>` |
| Ping gets no reply | Wiring, power, or RF settings mismatch | Check all cables, power, antennas, and RF values on both modules |
| Modules do not appear in Network Topology | RF settings differ or antennas are not connected | Match all RF settings and verify both antennas on each module |
| Module restarts repeatedly | Chip temperature above 94 °C | Improve airflow, reduce TX power, and keep antennas separated for bench tests |
| Ethernet link does not come up | Adapter power saving | Disable Energy Efficient Ethernet and Ultra Low Power Mode in the adapter properties |

## Related documents

- [`CONTRACT.md`](CONTRACT.md): stream format and rules
- [`../tools/setup/README.md`](../tools/setup/README.md): host IP configuration
- [`../tools/firewall/FIREWALL.md`](../tools/firewall/FIREWALL.md): host firewall rules
