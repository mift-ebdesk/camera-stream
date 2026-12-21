"""Runtime: process supervision, statistics, relay forwarder, error hints.

- relay datagram forwarder: M2 (engine-free, see ARCHITECTURE section 4.3)
- supervision + stats parsing: M2 (ffmpeg) / M3 (gstreamer)
- error -> hint mapping: M5
"""
