# IP and firewall setup

## Purpose

Configures the TX or RX laptop Ethernet adapter for the VDLINK link: static IP, no gateway or DNS, optional `VDLINK` firewall group, and optional DHCP restore. The tool changes real network and firewall settings, so use it only on the adapter dedicated to VDLINK.

## Prerequisites

- Windows 10/11 with PowerShell 5.1, or Linux with `nmcli` and optional `ufw`.
- Administrator rights for real changes. `-WhatIf` / `--what-if` can run without administrator rights.
- The correct adapter name. The Windows default is `Ethernet`; Linux requires `--adapter`.
- Do not use this on a Wi-Fi adapter or an office LAN adapter that is in active use.

## Usage

### Windows

Preview the plan without changing anything:

```cmd
tools\setup\setup-ip.cmd --what-if --ip 192.168.1.101
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup\setup-ip.ps1 -WhatIf -Ip 192.168.1.101 -Firewall
```

Set a static IP (TX laptop example):

```cmd
tools\setup\setup-ip.cmd --ip 192.168.1.101
```

Set a static IP and create the `VDLINK` firewall group (UDP 1234 and ICMP Echo from the local subnet):

```cmd
tools\setup\setup-ip.cmd --ip 192.168.1.102 --firewall
```

Restore DHCP and remove the `VDLINK` firewall group:

```cmd
tools\setup\setup-ip.cmd --restore
```

PowerShell options:

| Parameter | Default | Meaning |
|---|---|---|
| `-Ip` | - | Static IPv4 address; required unless `-Restore` is used |
| `-Adapter` | `Ethernet` | Adapter name |
| `-Mask` | `255.255.255.0` | Subnet mask |
| `-Firewall` | - | Create inbound rules for UDP 1234 and ICMP Echo from `192.168.1.0/24` |
| `-Restore` | - | Restore DHCP/DNS and remove the `VDLINK` firewall group |
| `-WhatIf` | - | Print the plan without changes; no administrator rights required |

### Linux/Jetson (not yet tested)

```sh
sudo ./tools/setup/setup-ip.sh --ip 192.168.1.101 --adapter eth0
sudo ./tools/setup/setup-ip.sh --ip 192.168.1.102 --adapter eth0 --firewall
sudo ./tools/setup/setup-ip.sh --restore --adapter eth0
```

On Linux, `--firewall` opens UDP 1234 through `ufw`. It does not create the Windows `VDLINK` group or open ICMP explicitly.

### Backup

Before changing the IP, the PowerShell version saves the previous IPv4 configuration to `setup-ip.backup.json` in this folder. The file is ignored by Git.

### Firewall scope

- The Windows `--firewall` option opens UDP `1234` and ICMP from `192.168.1.0/24`.
- Alternate speedtest ports such as `9200` are not opened automatically. See [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md).

## Verification

- `-WhatIf` exits with code 0 and prints the plan.
- After applying the settings, `Get-NetIPAddress` shows `192.168.1.x/24` on the adapter with no gateway.
- `Get-NetFirewallRule -Group VDLINK` shows the UDP 1234 and ICMP rules after `-Firewall`.
- `-Restore` returns the adapter to DHCP and removes the `VDLINK` group.

## Troubleshooting

| Symptom | Solution |
|---|---|
| Adapter is not found | Check the name with `Get-NetAdapter` and pass it with `-Adapter` |
| Elevation is requested | Run from an administrator terminal or approve the UAC prompt |
| Internet stops working after setup | Make sure setup runs only on the dedicated VDLINK adapter |
| Port 9200 remains blocked | Add a manual rule; setup opens only 1234 |

## Related documents

- [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md)
- [`../../docs/VLINK-TX.md`](../../docs/VLINK-TX.md)
- [`../../docs/VLINK-RX.md`](../../docs/VLINK-RX.md)
