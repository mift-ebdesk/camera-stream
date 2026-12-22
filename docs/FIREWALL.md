# FIREWALL

Which ports and rules must be open for camera-stream over the radio link,
how to check them, and how to fix them without disabling the firewall.

See also: [setup.md](setup.md) (the `setup-ip` script) ·
[VDLINK.md](VDLINK.md) (radio hardware) · [cli.md](cli.md) (commands).

## Port map

| Service | Protocol | Port | Direction | Notes |
|---|---|---|---|---|
| Ping | ICMPv4 Echo (type 8) | - | inbound | basic check; opened by `setup-ip --firewall` |
| Video | UDP | `1234` | inbound | media base port; also default for speedtest and udpcheck |
| Control channel | TCP | `1236` | inbound **on the TX** | RX connects to the TX; also used by `camstream status --tx-host` |
| Extra media ports | UDP | `1235`, `1236`, ... | inbound | port map: one port per extra source (`media_base + index`) |
| Speedtest alongside video | UDP | `9200` | inbound | move speedtest here when video uses 1234 |
| Multi-peer speedtest | UDP | `9201`, `9202`, ... | inbound | one port per RX |
| Module web UI | TCP/HTTP | `80` | outbound | laptop → module IP only; no inbound rule |

One UDP port serves one receiver per host. Broadcast uses the same ports;
the RX binds `0.0.0.0` and the rule must cover the adapter's network profile
(usually Private or Domain). For multi-peer tests, open one inbound rule per
RX port, or a port range under the `VDLINK` group.

## Quick checks (PowerShell, no admin needed)

```powershell
Get-NetIPAddress -AddressFamily IPv4 |
  Format-Table InterfaceAlias, IPAddress, PrefixLength       # 1. IPs on <SUBNET>, no gateway
ping -n 4 <RX_HOST>                                          # 2. ICMP + route
netstat -ano | findstr :1234                                 # 3. receiver is listening
Get-NetFirewallRule -Group VDLINK |                          # 4. rules exist
  Format-Table DisplayName, Enabled, Direction, Action
Get-NetConnectionProfile |                                   # 5. network profile
  Format-Table Name, InterfaceAlias, NetworkCategory
```

`setup-ip --firewall` creates the `VDLINK` rule group (`VDLINK UDP 1234`,
`VDLINK ICMP Echo`) with `Profile Any`. A passed ping does **not** prove UDP
works — rules are per protocol/port. `Test-NetConnection` tests TCP only;
never conclude UDP is closed from it.

Real UDP test: `camstream doctor --fix` ensures the tools, then
`camstream speedtest rx --port 1234` on RX and
`camstream speedtest tx --peer RX_HOST --mode monitor --rate 6 --duration 10`
on TX. TX must show the RX receive rate close to its send rate.

## Fixing

### setup-ip with firewall (main method)

On the affected host, administrator rights:

```powershell
scripts\setup-ip.cmd --ip RX_HOST --firewall     # preview first: -WhatIf
```

It saves the previous IPv4 setup to `setup-ip.backup.json`, sets a static IP
(no gateway/DNS), and creates the `VDLINK` group with UDP 1234 + ICMP Echo
from `<SUBNET>`. **It does not open 1236, 9200 or 9201+** — add those
manually when needed.

### Manual rules (administrator PowerShell)

```powershell
New-NetFirewallRule -DisplayName "VDLINK UDP 1234" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol UDP -LocalPort 1234 -RemoteAddress "<SUBNET>" -Profile Any
New-NetFirewallRule -DisplayName "VDLINK TCP 1236" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol TCP -LocalPort 1236 -RemoteAddress "<SUBNET>" -Profile Any
New-NetFirewallRule -DisplayName "VDLINK UDP 9200" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol UDP -LocalPort 9200 -RemoteAddress "<SUBNET>" -Profile Any
New-NetFirewallRule -DisplayName "VDLINK ICMP Echo" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol ICMPv4 -IcmpType 8 -RemoteAddress "<SUBNET>" -Profile Any
```

netsh equivalents: `netsh advfirewall firewall add rule name="..." dir=in
action=allow protocol=UDP localport=1234 remoteip=<SUBNET>`.

Remove rules: `Get-NetFirewallRule -Group VDLINK | Remove-NetFirewallRule`.
`setup-ip.cmd --restore` removes the `VDLINK` group **and** returns the
adapter to DHCP — do not use it to remove rules only.

### Linux / Jetson

```bash
sudo ufw allow 1234/udp
sudo ufw allow 1236/tcp        # only on the TX (control channel)
sudo ufw allow proto icmp from <SUBNET>
sudo ufw status verbose
```

## Verification after repair

1. `ping -n 4 <RX_HOST>` gets replies.
2. `Get-NetUDPEndpoint -LocalPort 1234` shows the receiver.
3. `Get-NetFirewallRule -Group VDLINK` lists UDP 1234 + ICMP (and TCP 1236
   on the TX).
4. `camstream speedtest` shows RX rate, loss, jitter, RTT.
5. Repeat with `--port 9200` on both sides when testing alongside video.

## Symptoms and solutions

| Symptom | Common cause | Solution |
|---|---|---|
| Ping gets no reply | ICMP blocked, subnet mismatch, or route via Wi-Fi | Check IP, add ICMP rule, disable Wi-Fi on the same subnet |
| Ping OK, speedtest silent | UDP 1234 blocked on RX | Open UDP 1234 inbound |
| RX shows rate, TX waits for telemetry | Return path RX→TX blocked, or `--no-reverse` | Check TX firewall; keep reverse enabled |
| `camstream rx` cannot reach control | TCP 1236 blocked on TX | Open TCP 1236 inbound on the TX |
| Bind failure (`WinError 10048`) | Port already in use | Stop the other process or change `--port` |
| Works, then stops after reboot | Rules not persistent or profile changed | Recreate the `VDLINK` group, check profile |
| `Test-NetConnection` fails while UDP works | That tool tests TCP | Use `camstream udpcheck` / `speedtest` instead |

## Speedtest alongside video

Video and speedtest share the radio bandwidth (at most 24 Mbps per node).
Run video on 1234 and speedtest on 9200 with the 9200 rule open on RX. The
result reflects the link under shared load, not pure capacity; encoding on
TX also uses CPU and can disturb pacing. For capacity figures, run speedtest
alone.

## See also

- [setup.md](setup.md) — `setup-ip` usage and the backup file
- [VDLINK.md](VDLINK.md) — hardware setup and module configuration
- [GUIDES.md](GUIDES.md) — speedtest and udpcheck recipes
