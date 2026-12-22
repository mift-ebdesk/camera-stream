# Device scripts (ops, run once per device)

These are operations scripts, not part of the `camstream` package. They
change real network/firewall/package settings — review every command with
`--what-if` / `-WhatIf` first, and never run them on an adapter that is in
active use (office LAN, Wi-Fi).

## install.* — one-command environment setup (recommended)

```sh
scripts/install.sh             # Linux / Jetson
scripts\install.cmd            # Windows (wraps install.ps1)
scripts\install.cmd -WhatIf    # preview the fix plan, change nothing
```

Thin bootstrap, no virtual environment (by design):

1. finds Python (>= 3.10; Jetson needs JetPack 6 — JetPack 5 ships 3.8),
2. `pip install --user -e .` the camstream package (tiny; PEP 668 refusal on
   Ubuntu 23+/Debian 12 is explained, never silently forced),
3. runs **`camstream doctor --fix`** — the single source of truth — which
   installs the missing system packages (ffmpeg, GStreamer + PyGObject,
   v4l-utils) with your confirmation, then re-verifies everything.

On Windows the ffmpeg engine is the realistic path (this installer does not
install GStreamer/PyGObject; `--engine auto` falls back to ffmpeg).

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
