"""camstream — camera-stream v2 package.

One program, three roles (tx / rx / relay), two engines (gstreamer, ffmpeg).
Python is the control plane only: video frames never enter this package.

See ARCHITECTURE.md for the design and PLAN.md / tasks/ for the roadmap.
"""

__version__ = "0.1.0.dev0"
