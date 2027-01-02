import logging

from jarvia.heard_log import DROPPED_MUTED, LARGEST_LOG_BYTES, PASSED_ON, HeardLog


def made_up_clock():
    return 1_000_000.0


def log_lines(helper_folder):
    return (helper_folder / ".jarvia" / "heard.log").read_text().splitlines()


def test_a_line_has_the_time_the_outcome_and_the_text(tmp_path):
    HeardLog(tmp_path, made_up_clock).add(PASSED_ON, "Where is the answer?")

    (line,) = log_lines(tmp_path)
    moment, outcome, text = line.split(maxsplit=2)
    assert moment.startswith("1970-01-1") and "T" in moment
    assert outcome == PASSED_ON
    assert text == "Where is the answer?"


def test_the_texts_start_in_one_column(tmp_path):
    heard_log = HeardLog(tmp_path, made_up_clock)
    heard_log.add(PASSED_ON, "One.")
    heard_log.add("dropped-jarvia-spoke", "Two.")

    first_line, second_line = log_lines(tmp_path)
    assert first_line.index("One.") == second_line.index("Two.")


def test_a_text_with_a_line_break_is_written_on_one_line(tmp_path):
    HeardLog(tmp_path, made_up_clock).add(DROPPED_MUTED, "First part\nsecond part")

    (line,) = log_lines(tmp_path)
    assert line.split(maxsplit=2)[1:] == [DROPPED_MUTED, "First part second part"]


def test_a_file_over_the_limit_keeps_its_newer_half(tmp_path):
    heard_log = HeardLog(tmp_path, made_up_clock)
    heard_log.add(PASSED_ON, "Line 1 is the oldest.")
    log_path = tmp_path / ".jarvia" / "heard.log"
    old_line = "1970-01-12T00:00:00 passed-on             " + "x" * 200 + "\n"
    with log_path.open("a") as log_file:
        log_file.write(old_line * (LARGEST_LOG_BYTES // len(old_line) + 1))

    heard_log.add(PASSED_ON, "The newest line.")

    lines = log_lines(tmp_path)
    assert log_path.stat().st_size <= LARGEST_LOG_BYTES // 2 + 300
    assert lines[-1].endswith("The newest line.")
    assert all(line.startswith("1970-") for line in lines)
    assert not any("Line 1 " in line for line in lines)


def test_a_failure_to_write_is_logged_and_ignored(tmp_path, caplog):
    missing_folder = tmp_path / "missing"

    with caplog.at_level(logging.ERROR):
        HeardLog(missing_folder, made_up_clock).add(PASSED_ON, "Hello.")

    assert "heard_line_not_logged" in caplog.text
    assert not missing_folder.exists()
