"""The `jarvia` command."""

import argparse

from jarvia import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="jarvia",
        description="A voice in front of your Claude Code sessions.",
    )
    parser.add_argument("--version", action="version", version=f"jarvia {__version__}")
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
