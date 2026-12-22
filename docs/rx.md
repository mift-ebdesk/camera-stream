# Receiver (rx)

## Purpose

Receive MPEG-TS/UDP streams, decode and display them, run headless, and/or
record MP4 with stream copy (no re-encode). Two modes: interactive (control
channel with a TX) or static `--listen`.

## Prerequisites

- `camstream doctor` green for the chosen engine.
- For interactive mode: the TX running with its control port reachable.
- For static mode: the TX's port map (deterministic: media_base + sorted
  source index — see `camstream tx --print-port-map`).

## Steps

1. Interactive — connect, pick sources, watch:

   ```sh
   camstream rx --tx-host TX_HOST
   camstream rx --tx-host TX_HOST --source t1,go2 --headless
   camstream rx --tx-host TX_HOST --record "rec/{source}.mp4"
   ```

   The RX reads the advertised port map from the TX's `ready` event, starts
   only confirmed-active sources, and sends `stop` on exit. Second
   connections stay connected as read-only viewers.

2. Static — no control channel, ports from the deterministic map:

   ```sh
   camstream rx --listen --source t1,thermal --port 1234 --headless --record
   ```

3. Display is the default (one window per source); `--headless` reports
   per-source frame counts instead; `--record-dir` / `CAMSTREAM_RECORD_DIR`
   choose where recordings land.

## Verification

- Recording: `ffprobe -v error -select_streams v:0 -show_entries
  stream=codec_name,width,height,avg_frame_rate rec/t1.mp4` must report
  h264 at the profile resolution with fps > 20 on loopback.
- `camstream status --tx-host TX_HOST` shows the TX state as a read-only
  viewer (it never takes the controller slot).

## Troubleshooting

- "no selected source started on TX": the TX reported `source_error` —
  check the TX log; `busy` means another RX is the controller (this
  connection stays as a viewer).
- "Connection refused / cannot reach TX control": TX not running in
  interactive mode — or use `--listen` with the known port map.
- Recording prompts/hangs: never happens — recordings overwrite with `-y`
  and the engine's stdin is detached; a leftover from a killed run is
  replaced.
- No video but no errors: confirm the TX is streaming and the port matches
  (`camstream tx --print-port-map`).
