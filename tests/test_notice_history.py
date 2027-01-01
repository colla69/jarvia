from datetime import datetime

from jarvia.notice_history import PastNotice, recent_notices


def test_the_newest_notice_comes_first(tmp_path):
    log_path = tmp_path / "notices.log"
    log_path.write_text(
        "2027-01-01 10:00:00 The build is done.\n2027-01-01 10:05:00 Alpha asks a question.\n"
    )

    assert recent_notices(log_path, 5) == [
        PastNotice(datetime(2027, 1, 1, 10, 5, 0), "Alpha asks a question."),
        PastNotice(datetime(2027, 1, 1, 10, 0, 0), "The build is done."),
    ]


def test_at_most_count_notices_come_back(tmp_path):
    log_path = tmp_path / "notices.log"
    lines = [f"2027-01-01 10:00:0{second} Notice {second}.\n" for second in range(5)]
    log_path.write_text("".join(lines))

    assert [notice.text for notice in recent_notices(log_path, 2)] == ["Notice 4.", "Notice 3."]


def test_a_line_without_a_time_is_left_out(tmp_path):
    log_path = tmp_path / "notices.log"
    log_path.write_text(
        "2027-01-01 10:00:00 Good.\nno time here\n2027-13-01 10:00:00 Bad month.\n"
        "2027-01-0110:00:00 No space.\n"
    )

    assert [notice.text for notice in recent_notices(log_path, 10)] == ["Good."]


def test_no_log_gives_an_empty_list(tmp_path):
    assert recent_notices(tmp_path / "notices.log", 5) == []
