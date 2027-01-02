"""The programs of the desktop on Linux, read through AT-SPI: the `Apps` of `jarvia.app_control`.

Each request goes to `jarvia/atspi_worker.py`, as for the browser, and names the program.
"""

from jarvia.app_control import AppError, AppItem, Program
from jarvia.atspi_client import WORKER_SECONDS, AtspiWorker


class LinuxApps:
    def __init__(
        self,
        worker_command: list[str] | None = None,
        worker_seconds: float = WORKER_SECONDS,
    ) -> None:
        self._worker = AtspiWorker(AppError, "the programs", worker_command, worker_seconds)

    def programs(self) -> list[Program]:
        answer = self._worker.ask({"action": "programs"})
        return [
            Program(listed["index"], listed["name"], tuple(listed["windows"]))
            for listed in answer["programs"]
        ]

    def items(self, program: Program) -> list[AppItem]:
        request = {"action": "items", "program": {"index": program.index, "name": program.name}}
        answers = self._worker.ask(request)["items"]
        return [_app_item(answer, program.name) for answer in answers]

    def press(self, item: AppItem) -> str:
        return self._worker.ask(_item_request("press", item))["title"]

    def focus(self, item: AppItem) -> bool:
        return self._worker.ask(_item_request("focus", item))["active"]


def _item_request(action: str, item: AppItem) -> dict:
    program = {"index": item.path[0], "name": item.program_name}
    worker_item = {"role": item.role, "name": item.name, "path": list(item.path)}
    return {"action": action, "item": worker_item, "program": program}


def _app_item(answer: dict, program_name: str) -> AppItem:
    return AppItem(
        number=answer["number"],
        role=answer["role"],
        name=answer["name"],
        path=tuple(answer["path"]),
        window_title=answer["window_title"],
        program_name=program_name,
        can_press=answer["can_press"],
        is_in_terminal=answer["in_terminal"],
    )

