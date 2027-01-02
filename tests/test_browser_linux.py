import sys

import pytest

from jarvia.atspi_worker import MISSING_GI_MESSAGE, NO_READABLE_WINDOW_MESSAGE
from jarvia.browser_control import BrowserError, PageItem
from jarvia.browser_linux import WORKER_FILE, LinuxBrowser


def fake_worker(tmp_path, body):
    """A worker process that runs `body` in place of the real one, with the same Python."""
    script = tmp_path / "fake_worker.py"
    script.write_text("import json, sys, time\nrequest = json.loads(sys.stdin.read())\n" + body)
    return [sys.executable, "-I", str(script)]


def answering(tmp_path, answer):
    return fake_worker(tmp_path, f"print(json.dumps({answer!r}))\n")


def test_a_missing_gi_names_the_packages(tmp_path):
    browser = LinuxBrowser(answering(tmp_path, {"error": MISSING_GI_MESSAGE}))

    with pytest.raises(BrowserError) as failure:
        browser.tabs()

    assert "python-gobject and at-spi2-core" in str(failure.value)


def test_no_readable_window_names_the_start_option(tmp_path):
    browser = LinuxBrowser(answering(tmp_path, {"error": NO_READABLE_WINDOW_MESSAGE}))

    with pytest.raises(BrowserError) as failure:
        browser.items()

    assert "--force-renderer-accessibility" in str(failure.value)


def test_a_worker_that_hangs_gives_an_error(tmp_path):
    browser = LinuxBrowser(fake_worker(tmp_path, "time.sleep(30)\n"), worker_seconds=0.5)

    with pytest.raises(BrowserError) as failure:
        browser.tabs()

    assert "did not answer within 0.5 seconds" in str(failure.value)


def test_the_request_holds_the_item_and_the_answer_becomes_items(tmp_path):
    echo = fake_worker(
        tmp_path,
        "print(json.dumps({'title': request['action'] + ' ' + request['item']['name']}))\n",
    )
    item = PageItem(1, "push button", "Play", (0, 1, 4), "A made-up page")

    assert LinuxBrowser(echo).press(item) == "press Play"

    listed = {
        "items": [
            {
                "number": 1,
                "role": "page tab",
                "name": "News",
                "path": [0, 1, 2],
                "window_title": "News",
                "selected": True,
            }
        ]
    }
    assert LinuxBrowser(answering(tmp_path, listed)).tabs() == [
        PageItem(1, "page tab", "News", (0, 1, 2), "News", is_selected=True)
    ]


def test_the_real_worker_refuses_without_gi_in_one_answer():
    # Setting the module to None makes each `import gi` fail, also where `gi` is installed.
    run_without_gi = (
        "import runpy, sys\n"
        "sys.modules['gi'] = None\n"
        f"runpy.run_path({str(WORKER_FILE)!r}, run_name='__main__')\n"
    )
    browser = LinuxBrowser([sys.executable, "-I", "-c", run_without_gi])

    with pytest.raises(BrowserError) as failure:
        browser.tabs()

    assert str(failure.value) == MISSING_GI_MESSAGE
