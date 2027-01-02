"""The browser on Linux, read through AT-SPI: the `Browser` of `jarvia.browser_control`.

The Python of Jarvia has no `gi`, so each request goes to `jarvia/atspi_worker.py`, which runs
with the Python of the system and answers in JSON.
"""

from dataclasses import asdict

from jarvia.atspi_client import WORKER_FILE, WORKER_SECONDS, AtspiWorker
from jarvia.browser_control import BrowserError, PageItem

__all__ = ["WORKER_FILE", "LinuxBrowser"]


class LinuxBrowser:
    def __init__(
        self,
        worker_command: list[str] | None = None,
        worker_seconds: float = WORKER_SECONDS,
    ) -> None:
        self._worker = AtspiWorker(BrowserError, "the browser", worker_command, worker_seconds)

    def tabs(self) -> list[PageItem]:
        return _page_items(self._worker.ask({"action": "tabs"})["items"])

    def items(self) -> list[PageItem]:
        return _page_items(self._worker.ask({"action": "items"})["items"])

    def press(self, item: PageItem) -> str:
        return self._worker.ask({"action": "press", "item": asdict(item)})["title"]

    def focus(self, item: PageItem) -> bool:
        return self._worker.ask({"action": "focus", "item": asdict(item)})["active"]


def _page_items(answers: list[dict]) -> list[PageItem]:
    return [
        PageItem(
            number=answer["number"],
            role=answer["role"],
            name=answer["name"],
            path=tuple(answer["path"]),
            window_title=answer["window_title"],
            is_selected=answer["selected"],
        )
        for answer in answers
    ]
