"""Control channel (TCP JSON-lines protocol v2).

Implemented in M3: hello/select/stop/status/ping, ready/status/error/pong
with the advertised port map, one exclusive controller plus read-only
viewers. See tasks/m3-gstreamer-control.md and ARCHITECTURE section 8.
"""
