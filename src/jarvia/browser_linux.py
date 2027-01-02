"""The browser on Linux, read through AT-SPI: the `Browser` of `jarvia.browser_control`.

The Python of Jarvia has no `gi`, so each request goes to `jarvia/atspi_worker.py`, which runs
with the Python of the system and answers in JSON.
"""

import json
import subprocess
from dataclasses import asdict
from pathlib import Path

from jarvia.browser_control import BrowserError, PageItem

SYSTEM_PYTHON = "/usr/bin/python3"
WORKER_FILE = Path(__file__).with_name("atspi_worker.py")
WORKER_SECONDS = 10


class LinuxBrowser:
    def __init__(
        self,
        worker_command: list[str] | None = None,
        worker_seconds: float = WORKER_SECONDS,
    ) -> None:
        self._worker_command = worker_command or [SYSTEM_PYTHON, "-I", str(WORKER_FILE)]
        self._worker_seconds = worker_seconds

    def tabs(self) -> list[PageItem]:
        return _page_items(self._ask({"action": "tabs"})["items"])

    def items(self) -> list[PageItem]:
        return _page_items(self._ask({"action": "items"})["items"])

    def press(self, item: PageItem) -> str:
        return self._ask({"action": "press", "item": asdict(item)})["title"]

    def focus(self, item: PageItem) -> bool:
        return self._ask({"action": "focus", "item": asdict(item)})["active"]

    def _ask(self, request: dict) -> dict:
        try:
            finished = subprocess.run(
                self._worker_command,
                input=json.dumps(request),
                capture_output=True,
                text=True,
                timeout=self._worker_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise BrowserError(
                f"The browser did not answer within {self._worker_seconds:g} seconds. "
                "Use the screen."
            ) from error
        except FileNotFoundError as error:
            raise BrowserError(
                f"Jarvia cannot read the browser, because {self._worker_command[0]} is missing."
            ) from error
        try:
            answer = json.loads(finished.stdout)
        except json.JSONDecodeError as error:
            raise BrowserError("Jarvia could not read the answer about the browser.") from error
        if "error" in answer:
            raise BrowserError(answer["error"])
        return answer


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
