"""camstream — camera-stream v2 package.

One program, three roles (tx / rx / relay), two engines (gstreamer, ffmpeg).
Python is the control plane only: video frames never enter this package.

See ARCHITECTURE.md for the design.
"""

__version__ = "0.1.0.dev0"
