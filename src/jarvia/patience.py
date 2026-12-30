"""Notices that an answer takes long, so the owner can hear a few words instead of silence."""

import queue
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass

DEFAULT_ACKNOWLEDGE_AFTER_SECONDS = 2.0

# Python refuses to wait longer than TIMEOUT_MAX, and TOML allows the number `inf`. Half of it
# is still more than a hundred years, and leaves room for rounding.
_LONGEST_WAIT_SECONDS = threading.TIMEOUT_MAX / 2


@dataclass(frozen=True)
class _EndOfPieces:
    error: BaseException | None = None


def with_acknowledgement(
    pieces: Iterator[str], after_seconds: float, acknowledge: Callable[[], None]
) -> Iterator[str]:
    """Yield the same pieces. Call `acknowledge` once if the first one takes too long.

    If the caller stops early, the background thread still reads `pieces` to their end.
    """
    arrivals: queue.Queue[str | _EndOfPieces] = queue.Queue()
    threading.Thread(target=_hand_over, args=(pieces, arrivals), daemon=True).start()

    try:
        arrival = arrivals.get(timeout=min(after_seconds, _LONGEST_WAIT_SECONDS))
    except queue.Empty:
        acknowledge()
        arrival = arrivals.get()

    while not isinstance(arrival, _EndOfPieces):
        yield arrival
        arrival = arrivals.get()
    if arrival.error is not None:
        raise arrival.error


def _hand_over(pieces: Iterator[str], arrivals: "queue.Queue[str | _EndOfPieces]") -> None:
    try:
        for piece in pieces:
            arrivals.put(piece)
    except BaseException as error:
        # Every kind of exception is handed over. Otherwise the caller would wait forever.
        arrivals.put(_EndOfPieces(error))
    else:
        arrivals.put(_EndOfPieces())
