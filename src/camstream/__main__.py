"""Allow `python -m camstream`."""

from camstream.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
