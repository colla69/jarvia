import sys

from jarvia.app_control import AppItem, Program, matching_programs
from jarvia.app_linux import LinuxApps


def echoing_worker(tmp_path, answer_code):
    """A worker that answers with `answer_code`, a Python expression over `request`."""
    script = tmp_path / "fake_worker.py"
    script.write_text(
        "import json, sys\nrequest = json.loads(sys.stdin.read())\n"
        f"print(json.dumps({answer_code}))\n"
    )
    return [sys.executable, "-I", str(script)]


def test_the_request_for_items_names_the_program(tmp_path):
    answer = (
        "{'items': [{'number': 1, 'role': 'push button', 'name': request['program']['name'],"
        " 'path': [request['program']['index'], 0, 2], 'window_title': 'Made-up',"
        " 'selected': False, 'can_press': False, 'in_terminal': False}]}"
    )
    apps = LinuxApps(echoing_worker(tmp_path, answer))

    [item] = apps.items(Program(4, "made-up settings", ("Made-up",)))

    assert (item.name, item.path, item.program_name) == (
        "made-up settings",
        (4, 0, 2),
        "made-up settings",
    )
    assert item.can_press is False


def test_a_press_names_the_program_of_the_item(tmp_path):
    answer = "{'title': request['action'] + ' ' + request['program']['name']}"
    item = AppItem(1, "push button", "Apply", (4, 0, 2), "Made-up", "made-up settings")

    assert LinuxApps(echoing_worker(tmp_path, answer)).press(item) == "press made-up settings"


def test_the_programs_are_matched_by_name_or_window_title():
    settings = Program(1, "made-up settings", ("Made-up Settings",))
    editor = Program(2, "made-up editor", ("NOTES - Editor",))

    assert matching_programs([settings, editor], "Notes") == [editor]
    assert matching_programs([settings, editor], "MADE-UP") == [settings, editor]
