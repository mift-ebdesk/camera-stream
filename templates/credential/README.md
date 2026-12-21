# IP credentials

Device IP addresses are local credentials and are not stored in code or committed documentation.

## Setup

1. Copy `ips.example.env` to `ips.env` in this folder.
2. Replace the example addresses with your real addresses.
3. Keep `ips.env` private; it is ignored by Git.

```sh
cp templates/credential/ips.example.env templates/credential/ips.env
```

On Windows, copy the file in Explorer or with `copy templates\credential\ips.example.env templates\credential\ips.env`.

## File format

`ips.env` uses `KEY=VALUE` lines. Lines starting with `#` and blank lines are ignored.

| Key | Meaning |
|---|---|
| `TX_HOST` | TX host IP address |
| `RX_HOST` | RX host IP address |
| `RELAY_HOST` | Relay host IP address |
| `TX_MODULE_IP` | TX VDLINK module web UI IP address |
| `RX_MODULE_IP` | RX VDLINK module web UI IP address |
| `SUBNET` | VDLINK subnet in CIDR notation, used for firewall rules |
| `MASK` | Subnet mask for static IP setup |
| `BROADCAST_ADDRESS` | Subnet broadcast address |

## Using keys in commands

Scripts accept a key name wherever they accept an IP address. The key is replaced with the value from `ips.env`:

```cmd
ffmpeg\tx\cli\tx.cmd --dest RX_HOST
ffmpeg\relay\cli\rly.cmd --source TX_HOST --dest RX_HOST
tools\setup\setup-ip.cmd --ip TX_HOST --firewall
tools\speedtest\cli-launcher\tx.cmd --peer RX_HOST
```

- When a relevant IP option is omitted, the script uses the default key from `ips.env` (for example `--dest` uses `RX_HOST`).
- A literal IP still works and overrides the file.
- `KEY:PORT` works for endpoint options, for example `RX_HOST:1234`.
- If a key is not defined in `ips.env`, the script exits with an error that points back to `ips.example.env`.
- If a key is defined with an empty value, the script exits with an error; fill in the value or remove the key.
- Without `ips.env`, scripts fall back to their previous CLI-required behavior.

Wildcard and loopback values (`0.0.0.0`, `127.0.0.1`, `255.255.255.255`) remain protocol defaults and are not stored here.
