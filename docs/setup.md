# Device setup & ops scripts

How to prepare a device (Linux, Jetson, Windows) for camera-stream. These
scripts are operations tooling — review every command with `--what-if` /
`-WhatIf` first, and never run them on an adapter that is in active use
(office LAN, Wi-Fi).

See also: [FIREWALL.md](FIREWALL.md) (ports and diagnosis) ·
[VDLINK.md](VDLINK.md) (radio link hardware) · [cli.md](cli.md) (`doctor`).

## install — one-command environment setup (recommended)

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

## setup-ip — static IP + firewall for the radio link

Configures the TX or RX host's Ethernet adapter for the radio link: static
IP, optional firewall rules, optional DHCP restore.

| Task | Windows | Linux |
|---|---|---|
| Preview | `setup-ip.cmd --what-if --ip TX_HOST` | `setup-ip.sh --what-if --adapter <name> --ip TX_HOST` |
| Apply + firewall | `setup-ip.cmd --ip TX_HOST -Firewall` | `setup-ip.sh --adapter <name> --ip TX_HOST --firewall` |
| Restore DHCP | `setup-ip.cmd --restore` | `setup-ip.sh --restore` |

- Addresses come from `config/local.env` (keys `TX_HOST`, `RX_HOST`, `MASK`,
  `BROADCAST_ADDRESS` — copy `config/local.env.example`) or literal
  `--ip`/`-Ip` values.
- The PowerShell version backs up the previous IPv4 configuration to
  `setup-ip.backup.json` in this folder before changing anything
  (git-ignored).
- Firewall rule names: `VDLINK UDP 1234` and `VDLINK ICMP Echo`.
  `--firewall` opens UDP 1234 + ICMP only; speedtest ports (9200+) must be
  opened manually — see [FIREWALL.md](FIREWALL.md).
- Wi-Fi can stay active for internet while the static IP is on the radio
  adapter, as long as the subnets do not overlap.
