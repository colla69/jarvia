"""Makes `python -m jarvia` work, which is how the service at login starts Jarvia."""

from jarvia.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
