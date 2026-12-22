# Device scripts (ops, run once per device)

These are operations scripts, not part of the `camstream` package. They
change real network/firewall settings — review every command with
`--what-if` / `-WhatIf` first, and never run them on an adapter that is in
active use (office LAN, Wi-Fi).

## setup-ip — static IP + firewall for the radio link

Configures the TX or RX host's Ethernet adapter for the radio link: static
IP, optional firewall rules, optional DHCP restore.

- Windows: `setup-ip.cmd --what-if --ip TX_HOST` (preview), add `-Firewall`
  for the firewall group, `-Restore` to return to DHCP.
- Linux: `setup-ip.sh --what-if --adapter <name> --ip TX_HOST`
  (uses `nmcli`; `--firewall` uses `ufw`).

Addresses come from `config/local.env` (keys `TX_HOST`, `RX_HOST`, `MASK`,
`BROADCAST_ADDRESS` — copy `config/local.env.example`) or literal
`--ip`/`-Ip` values. The PowerShell version backs up the previous IPv4
configuration to `setup-ip.backup.json` in this folder before changing
anything (git-ignored).

Firewall notes and port diagnosis live in `docs/FIREWALL.md`.

## installer — legacy dependency installer

Installs ffmpeg / GStreamer-adjacent packages and pip requirements
(`requirements.txt` here is informational). **Superseded by
`camstream doctor`**, which checks the environment and prints the exact
install commands for the current platform — use doctor first; fall back to
these scripts only on machines where you want a one-shot setup.
