# FFmpeg engine

The FFmpeg engine provides TX, RX, and relay implementations for the VDLINK stream. Each role has a command-line form and a Python form.

## Components

| Role | Command line (`cli/`) | Python (`py/`) | Guide |
|---|---|---|---|
| TX | `tx/cli/tx.cmd`, `tx.ps1`, `tx.sh` | `tx/py/tx.py` | [`tx/TX.md`](tx/TX.md) |
| RX | `rx/cli/rx.cmd`, `rx.ps1`, `rx.sh` | `rx/py/rx.py` | [`rx/RX.md`](rx/RX.md) |
| Relay | `relay/cli/rly.cmd`, `rly.ps1`, `rly.sh` | `relay/py/rly.py` | [`relay/RELAY.md`](relay/RELAY.md) |

The command-line and Python forms produce and consume the same stream, so a TX from one form can be received by an RX from the other.

## Shared prerequisites

- FFmpeg and `ffplay` on `PATH` for the command-line forms. On Windows, `winget install Gyan.FFmpeg` is the tested installation method.
- Python 3.10 or newer and the packages in [`tools/installer/requirements.txt`](../tools/installer/requirements.txt) for the Python forms.
- Laptop IP addresses and firewall rules prepared according to [`docs/VLINK-TX.md`](../docs/VLINK-TX.md) and [`docs/VLINK-RX.md`](../docs/VLINK-RX.md).

## Stream contract

All implementations follow [`docs/STREAM-CONTRACT.md`](../docs/STREAM-CONTRACT.md). The contract defines the codec, profiles, packet format, ports, recording behavior, and relay rules.
