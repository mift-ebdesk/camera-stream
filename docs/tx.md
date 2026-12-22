# Transmitter (tx)

## Purpose

Capture camera/synthetic sources on this host, encode H.264 (contract
format), and send MPEG-TS over UDP to one or more destinations across any
transparent IP link.

## Prerequisites

- `camstream doctor` green for the chosen engine (gst preferred; ffmpeg
  fallback).
- A config with `[sources.*]` and `[tx].sources` (or use ad-hoc `--source`
  flags), plus a destination (`--dest` or `config/local.env` `RX_HOST`).
- Camera profiles in `config/cameras/` when using named `v4l2` sources
  (`camstream cameras gen`).

## Steps

1. Preview the plan (never touches hardware):

   ```sh
   camstream tx --dry-run --print-port-map --all
   ```

2. Interactive mode (default) — TX idles until an RX selects sources:

   ```sh
   camstream tx --dest RX_HOST
   ```

3. Static mode — stream immediately, no control channel:

   ```sh
   camstream tx --all --dest RX_HOST --no-control
   camstream tx --camera thermal --profile hd --dest RX_HOST --no-control
   ```

4. Hardware-free bench (fake sources over loopback):

   ```sh
   camstream tx --source test:t1 --no-control --dest 127.0.0.1
   camstream tx --fake-sources go2 --dest 127.0.0.1        # real config, fake capture
   ```

## Verification

- `--dry-run` prints sources, port map and the bitrate guard verdict.
- During the run the dashboard/summary shows per-source frame counts and
  fps; loopback with an RX must exceed 20 fps on every profile.
- `camstream rx` on the peer (or `ffplay udp://...`) shows the stream.

## Troubleshooting

- "no destination": pass `--dest`, or set `RX_HOST` in `config/local.env`,
  or `[tx].destinations` in config.
- "element 'x264enc' not found": install gstreamer1.0-plugins-ugly, or run
  `--engine ffmpeg`.
- "rtp source ... requires the gstreamer engine": use `--engine gst` for
  RTP passthrough sources.
- Port busy: change `--port BASE` / `--source-port ID=PORT` or stop the
  other process.
- Camera rejected the capture size: try another `--profile` or regenerate
  the profile (`camstream cameras gen`).
