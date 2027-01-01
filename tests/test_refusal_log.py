import stat

import pytest

from jarvia.refusal_log import add_refusal, create_state_folder


def made_up_clock():
    return 1_000_000.0


def test_the_log_has_one_short_line_for_each_refusal(tmp_path):
    add_refusal(tmp_path, "made-up-rule", "rm a\nrm b", made_up_clock)
    add_refusal(tmp_path, "other-rule", "x" * 400, made_up_clock)

    first_line, second_line = (tmp_path / ".jarvia" / "refused.log").read_text().splitlines()
    assert first_line.endswith(" made-up-rule rm a rm b")
    assert second_line.endswith(" other-rule " + "x" * 300)
    assert first_line.startswith("1970-01-1")


def test_the_state_folder_stays_private(tmp_path):
    folder = create_state_folder(tmp_path)

    assert folder == tmp_path / ".jarvia"
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert (folder / ".gitignore").read_text() == "*\n"


def test_a_missing_helper_folder_is_not_created(tmp_path):
    with pytest.raises(FileNotFoundError):
        add_refusal(tmp_path / "missing", "made-up-rule", "ls", made_up_clock)
