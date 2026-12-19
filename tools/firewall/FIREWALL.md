# VDLINK firewall

This document explains how to check and fix Windows firewall settings so ping, video, and speedtest traffic work over the VDLINK link. Linux/Jetson is covered briefly and has not yet been tested.

## Purpose

- Know which ports and protocols must be allowed.
- Distinguish ping failure, UDP 1234 failure, and UDP 9200 failure.
- Know the safe check and repair commands without disabling the firewall completely.

## Port map

| Service | Protocol | Port | Direction | Notes |
|---|---|---|---:|---|
| Ping | ICMPv4 Echo (type 8) | - | inbound | Basic check and `setup-ip --firewall` |
| Video | UDP | `1234` | inbound | Also default speedtest and udp-test |
| Alternate speedtest | UDP | `9200` | inbound | When speedtest runs alongside video |
| Multi-peer speedtest | UDP | `9201`, `9202`, ... | inbound | One port per RX in a multi-peer test |
| Module web UI | TCP/HTTP | `80` | outbound | Only from the laptop to `192.168.1.1`; no inbound rule needed |

Serial/RS232 is not used. All test traffic runs over Ethernet RJ45 and is forwarded transparently by the module.

With the default settings, `1234` is shared by video, speedtest, and udp-test. One UDP port cannot be used by two receivers at the same time on the same RX laptop. To run speedtest alongside video, move speedtest to `9200`.

Video and speedtest broadcast still use the same UDP port; inbound rules for `1234`/`9200` apply to unicast and broadcast packets. RX should listen on `0.0.0.0`, and the firewall rule must allow the network profile used by the VDLINK adapter (usually Private or Domain).

For multi-peer testing, each RX uses its own port (`9201`, `9202`, and so on). Create an inbound rule for each port, or use a port range with the `VDLINK` group name.

## Quick checks

Run on the affected laptop. A normal PowerShell prompt is enough for checks; administrator rights are needed for repairs.

### 1. Confirm IP and subnet

```
Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.IPAddress -like '192.168.1.*' } |
  Format-Table InterfaceAlias, IPAddress, PrefixLength
```

TX must be `192.168.1.101/24`, RX must be `192.168.1.102/24`, with no gateway on the Ethernet adapter.

### 2. Check ping

```
ping -n 4 192.168.1.102
```

A successful ping means ICMP is allowed and the basic route works. A successful ping does **not** guarantee that UDP works, because firewall rules are separate per protocol and port.

### 3. Check that the UDP receiver is listening

On the RX laptop, while the receiver is running:

```
netstat -ano | findstr :1234
```

Or:

```
Get-NetUDPEndpoint -LocalPort 1234 | Format-Table LocalAddress, LocalPort, OwningProcess
```

Expected: `0.0.0.0:1234` owned by the Python process. If nothing appears, the receiver is not running or is using the wrong port.

### 4. Check firewall rules

```
Get-NetFirewallRule -Group VDLINK | Format-Table DisplayName, Enabled, Direction, Action
```

Or:

```
netsh advfirewall firewall show rule name=all | findstr /i "VDLINK"
```

Rules created by `setup-ip --firewall` are named `VDLINK UDP 1234` and `VDLINK ICMP Echo`.

### 5. Check the network profile

```
Get-NetConnectionProfile | Format-Table Name, InterfaceAlias, NetworkCategory
```

The `VDLINK` rule group uses `Profile Any`, so it remains active on both Private and Public profiles. If you create your own rules, make sure the profile matches.

### 6. Run a real UDP test

On RX:

```
tools\speedtest\cli-launcher\rx.cmd --port 1234 --plain
```

On TX:

```
tools\speedtest\cli-launcher\tx.cmd --peer 192.168.1.102 --port 1234 --mode monitor --duration 10 --plain
```

The test passes when TX shows an RX receive rate close to the send rate and RX shows a moving Mbps value. If TX stays in the waiting-for-telemetry state, packets reaching RX are probably blocked.

Note: `Test-NetConnection` only tests TCP. Do not use it to conclude that UDP 1234 is closed.

## Fixing

### Main method: setup-ip with firewall

On the RX laptop with administrator rights:

```
tools\setup\setup-ip.cmd --ip 192.168.1.102 --firewall
```

This command:

1. Saves the previous IPv4 configuration to `tools/setup/setup-ip.backup.json`.
2. Sets a static IP with no gateway and no DNS.
3. Creates the `VDLINK` rule group containing UDP 1234 and ICMP Echo from `192.168.1.0/24`.

Preview without changing anything:

```
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup\setup-ip.ps1 -WhatIf -Ip 192.168.1.102 -Firewall
```

### Manual rule for 1234

If you do not want to change the IP, open an **administrator** PowerShell and run one of these:

```
New-NetFirewallRule -DisplayName "VDLINK UDP 1234" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol UDP -LocalPort 1234 -RemoteAddress "192.168.1.0/24" -Profile Any
```

```
netsh advfirewall firewall add rule name="VDLINK UDP 1234" dir=in action=allow ^
  protocol=UDP localport=1234 remoteip=192.168.1.0/24
```

### Manual rule for 9200

Used when speedtest runs alongside video:

```
New-NetFirewallRule -DisplayName "VDLINK UDP 9200" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol UDP -LocalPort 9200 -RemoteAddress "192.168.1.0/24" -Profile Any
```

```
netsh advfirewall firewall add rule name="VDLINK UDP 9200" dir=in action=allow ^
  protocol=UDP localport=9200 remoteip=192.168.1.0/24
```

`setup-ip --firewall` does **not** open 9200. This rule must be added manually.

### Manual ICMP rule

```
New-NetFirewallRule -DisplayName "VDLINK ICMP Echo" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol ICMPv4 -IcmpType 8 -RemoteAddress "192.168.1.0/24" -Profile Any
```

### Removing rules

```
Get-NetFirewallRule -Group VDLINK | Remove-NetFirewallRule
```

Or a single rule:

```
Remove-NetFirewallRule -DisplayName "VDLINK UDP 9200"
```

Warning: `tools\setup\setup-ip.cmd --restore` removes the `VDLINK` group **and** returns the adapter to DHCP. Do not use it if you only want to remove firewall rules.

### Linux/Jetson, not yet tested

```
sudo ufw allow 1234/udp
sudo ufw allow 9200/udp
sudo ufw allow proto icmp from 192.168.1.0/24
sudo ufw status verbose
```

## Verification after repair

1. `ping -n 4 192.168.1.102` gets replies.
2. `Get-NetUDPEndpoint -LocalPort 1234` shows the Python receiver.
3. `Get-NetFirewallRule -Group VDLINK` contains UDP 1234 and ICMP rules.
4. Speedtest shows the RX receive rate, loss, jitter, and RTT.
5. For 9200, repeat with `--port 9200` on both sides.

## Symptoms and solutions

| Symptom | Common cause | Solution |
|---|---|---|
| Ping gets no reply | ICMP is blocked, the subnet differs, or the route uses Wi-Fi | Check the IP, create an ICMP rule, and disable Wi-Fi on the same subnet |
| Ping replies, but speedtest is silent | UDP 1234 is blocked | Open UDP 1234 on RX |
| UDP 1234 works, 9200 is silent | The 9200 rule is missing | Add the UDP 9200 rule |
| RX shows Mbps, TX waits for telemetry | Return traffic from RX to TX is blocked, or `--no-reverse` is active | Check the TX firewall and make sure reverse is enabled |
| Bind failure (`WinError 10048`) | The port is already used by another process, such as the video receiver | Stop the other process or change `--port` |
| Works, then stops after reboot | Rules were not persistent or the network profile changed | Recreate the `VDLINK` group and check the profile |
| Only ping works | Only ICMP is allowed | Add UDP rules for the required ports |
| `Test-NetConnection` fails while UDP works | That tool tests TCP | Use speedtest or udp-test instead of Test-NetConnection |

## Testing while sending camera video

- Video and speedtest share the same radio bandwidth, at most 24 Mbps per node.
- Run video on `1234` and speedtest on `9200`, with the UDP 9200 rule open on RX.
- The speedtest result reflects the link under shared load, not pure capacity. Loss may rise and throughput may decrease.
- Camera encoding on TX also uses CPU and can disturb pacing accuracy.
- For capacity figures, run speedtest alone without video.

## References

- `tools/setup/setup-ip.ps1`: creates `VDLINK` firewall rules and configures IP addresses.
- `tools/speedtest/README.md`: speedtest usage and port behavior.
- `docs/VLINK-TX.md` and `docs/VLINK-RX.md`: laptop and module preparation.

## Appendix: open UDP port 9200

The steps below have been run from an administrator PowerShell. Do them on **each RX laptop**. Opening 9200 on one RX does not open it on another.

### 1. Open an administrator PowerShell

Right-click **PowerShell** and select **Run as administrator**. From a normal PowerShell prompt, you can also run:

```
Start-Process powershell -Verb RunAs
```

### 2. Check existing rules

```
Get-NetFirewallRule -DisplayName "VDLINK UDP 9200" -ErrorAction SilentlyContinue
Get-NetUDPEndpoint -LocalPort 9200 -ErrorAction SilentlyContinue
```

### 3. Create the UDP 9200 inbound rule

```
New-NetFirewallRule -DisplayName "VDLINK UDP 9200" -Group "VDLINK" -Direction Inbound -Action Allow -Protocol UDP -LocalPort 9200 -RemoteAddress "192.168.1.0/24" -Profile Any
```

### 4. Verify the rule

```
Get-NetFirewallRule -DisplayName "VDLINK UDP 9200" | Format-List DisplayName,Enabled,Direction,Action,Profile
Get-NetFirewallRule -DisplayName "VDLINK UDP 9200" | Get-NetFirewallPortFilter
```

Expected result: `Enabled True`, `Inbound`, `Allow`, protocol `UDP`, port `9200`.

### 5. Quick UDP test

On RX:

```
py tools\udp-test\udp-test.py --mode recv --bind 0.0.0.0 --port 9200 --seconds 10
```

On TX:

```
py tools\udp-test\udp-test.py --mode send --peer 192.168.1.102 --port 9200 --seconds 5 --mbps 8
```

The test passes when RX receives packets and loss is 0%. Repeat for the second RX using its IP address.

### 6. Run speedtest

On RX:

```
tools\speedtest\cli-launcher\rx.cmd --port 9200
```

On TX:

```
tools\speedtest\cli-launcher\tx.cmd --peer 192.168.1.102 --port 9200 --mode monitor --rate 8 --duration 120
```

### 7. Remove the rule when finished

```
Remove-NetFirewallRule -DisplayName "VDLINK UDP 9200"
```

Note: if port `1234` is free on both RX laptops, there is no need to open 9200. `setup-ip --firewall` opens only `1234`; the 9200 rule above must be added manually.
