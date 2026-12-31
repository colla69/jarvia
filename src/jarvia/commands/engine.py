"""`jarvia engine`: builds the speech-to-text engine on this machine, or tells which one runs."""

import argparse
import importlib.metadata
import sys

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.helper import HelperError, ensure_helper_folder, helper_folder

EXIT_BUILD_FAILED = 1

STARTING_LINE = "Building the speech-to-text engine on {cores} core(s). This can take an hour."
FINISHED_LINE = "The speech-to-text engine is built. Restart Jarvia to use it."
HEADERS_HINT = (
    "The graphics card build needs the Vulkan and SPIR-V headers, "
    "for example the packages vulkan-headers and spirv-headers."
)


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser(
        "engine", help="build the speech-to-text engine on this machine, or show which one runs"
    )
    actions = parser.add_subparsers(dest="action", title="actions")
    building = actions.add_parser(
        "build", help="build the engine once, for a processor without AVX2 or for a graphics card"
    )
    building.add_argument(
        "--graphics-card", action="store_true", help="build the engine for a graphics card"
    )
    building.add_argument(
        "--cores",
        type=_core_count,
        default=1,
        help="how many processor cores the build may use (default: 1)",
    )
    actions.add_parser("status", help="tell whether a built engine is kept and which one runs")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    if arguments.action == "status":
        print(_status_line())
        return EXIT_OK
    return _build(arguments.cores, arguments.graphics_card)


def _build(cores: int, use_graphics_card: bool) -> int:
    from jarvia.voice import engine_build

    print(STARTING_LINE.format(cores=cores), flush=True)
    try:
        # The wheels folder lives in the helper folder, which must get its template first.
        ensure_helper_folder(helper_folder())
        wheel = engine_build.build_wheel(
            engine_build.wheels_folder(),
            sys.executable,
            cores,
            use_graphics_card,
            engine_build.run_command,
        )
        engine_build.install_wheel(sys.executable, wheel, engine_build.run_command)
    except (engine_build.EngineBuildFailed, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        if use_graphics_card:
            print(HEADERS_HINT, file=sys.stderr)
        return EXIT_BUILD_FAILED
    print(FINISHED_LINE)
    return EXIT_OK


def _status_line() -> str:
    from jarvia.voice.engine_build import built_wheel, wheels_folder
    from jarvia.voice.whisper_processor import installed_package_is_ready_made

    wheel = built_wheel(wheels_folder())
    kept = f"A built engine is kept: {wheel.name}." if wheel else "No built engine is kept."
    try:
        ready_made = installed_package_is_ready_made()
    except importlib.metadata.PackageNotFoundError:
        return f"{kept} No engine is installed."
    # Only the ready-made package for Linux can be told apart by its tag.
    running = "is" if ready_made else "is not"
    return f"{kept} The installed engine {running} the ready-made one for Linux."


def _core_count(text: str) -> int:
    try:
        cores = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if cores < 1:
        raise argparse.ArgumentTypeError("the build needs at least 1 core")
    return cores
