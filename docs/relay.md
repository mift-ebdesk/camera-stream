# Relay

## Purpose

Forward MPEG-TS/UDP datagrams unchanged between a TX and an RX that cannot
reach each other directly (e.g. a Raspberry Pi at the edge of the radio
mesh). The relay never decodes or encodes: it validates MPEG-TS framing,
prevents loops, and copies datagrams.

## Prerequisites

- Network reachability from the relay to the TX (upstream) and to the RX
  (downstream).
- Destination addresses must be **private or loopback IPv4** (contract
  rule).

## Steps

```sh
camstream relay --source TX_HOST:1234 --dest GCS_HOST --preview
```

- `--source HOST[:PORT]` — upstream MPEG-TS/UDP (required).
- `--dest IP[:PORT]` — one or more downstream destinations (repeatable /
  comma-separated).
- `--broadcast` + `--broadcast-address` — broadcast downstream (exclusive
  with `--dest`).
- `--bind` / `--port` — local listen address/port (default port = the
  source port).
- `--preview [PORT]` — duplicate the stream to a local port; watch with
  `ffplay udp://127.0.0.1:1235`.

## Verification

- The live table (or 5 s log lines with `-v`) shows received / forwarded /
  dropped_invalid / dropped_loop counts and bytes.
- Non-MPEG-TS payloads are dropped (`dropped_invalid`); datagrams echoing
  from a destination address are dropped (`dropped_loop`).

## Troubleshooting

- "relay source must be a private or loopback IPv4": contract rule — relays
  live on the private side of the link.
- "cannot resolve relay destination": use a literal IP or a key from
  `config/local.env`.
- Nothing forwarded: confirm the TX actually streams to the relay's listen
  port (`camstream tx --print-port-map`) and no firewall blocks the path
  (see `docs/FIREWALL.md`).
