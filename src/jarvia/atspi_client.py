"""Asks `jarvia/atspi_worker.py` one question, with the Python of the system, and reads its answer.

The Python of Jarvia has no `gi`, so the browser and the programs of the desktop are read in a
separate process. `jarvia.browser_linux` and `jarvia.app_linux` both use this.

    worker = AtspiWorker(BrowserError, "the browser")
    answer = worker.ask({"action": "tabs"})
"""

import json
import subprocess
from pathlib import Path

SYSTEM_PYTHON = "/usr/bin/python3"
WORKER_FILE = Path(__file__).with_name("atspi_worker.py")
WORKER_SECONDS = 10


class AtspiWorker:
    def __init__(
        self,
        error_type: type[Exception],
        subject: str,
        worker_command: list[str] | None = None,
        worker_seconds: float = WORKER_SECONDS,
    ) -> None:
        """`subject` names what is read, such as "the browser", in the sentences for the owner."""
        self._error_type = error_type
        self._subject = subject
        self._worker_command = worker_command or [SYSTEM_PYTHON, "-I", str(WORKER_FILE)]
        self._worker_seconds = worker_seconds

    def ask(self, request: dict) -> dict:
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
            raise self._error_type(
                f"{self._subject.capitalize()} did not answer within "
                f"{self._worker_seconds:g} seconds. Use the screen."
            ) from error
        except FileNotFoundError as error:
            python = self._worker_command[0]
            message = f"Jarvia cannot read {self._subject}, because {python} is missing."
            raise self._error_type(message) from error
        try:
            answer = json.loads(finished.stdout)
        except json.JSONDecodeError as error:
            message = f"Jarvia could not read the answer about {self._subject}."
            raise self._error_type(message) from error
        if "error" in answer:
            raise self._error_type(answer["error"])
        return answer
