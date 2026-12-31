import pytest

from jarvia.cli import main
from jarvia.notices import NoticeInbox


@pytest.mark.parametrize("arguments", [["The backup is done."], ["The", "backup", "is", "done."]])
def test_notify_puts_the_text_into_the_inbox(config_path, tmp_path, capsys, arguments):
    assert main(["notify", *arguments]) == 0

    assert capsys.readouterr() == ("", "")
    assert NoticeInbox(tmp_path / "notices").next_notice(0) == "The backup is done."


def test_notify_uses_the_config_file_named_on_the_command_line(config_path, tmp_path):
    helper = tmp_path / "other-helper"
    helper.mkdir()
    other_path = tmp_path / "other.toml"
    other_path.write_text(f'[brain]\nfolder = "{helper}"\n')

    assert main(["notify", "hello", "--config", str(other_path)]) == 0

    assert NoticeInbox(helper / "notices").next_notice(0) == "hello"


@pytest.mark.parametrize("config_text", ['[brain]\nfolder = "/made-up/helper"\n', "[brain\n"])
def test_notify_without_a_helper_folder_fails_with_one_line(config_path, capsys, config_text):
    config_path.write_text(config_text)

    assert main(["notify", "hello"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.count("\n") == 1


@pytest.mark.parametrize("another_jarvia_runs", [True, False])
def test_notify_and_session_do_not_depend_on_a_running_jarvia(
    config_path, tmp_path, desk, capsys, another_jarvia_runs
):
    desk.another_jarvia_runs = another_jarvia_runs

    assert main(["notify", "The backup is done."]) == 0
    assert main(["session", "list"]) == 0

    assert capsys.readouterr().out == "No session that I started is running.\n"
    assert NoticeInbox(tmp_path / "notices").next_notice(0) == "The backup is done."
    assert desk.show_requests == 0
