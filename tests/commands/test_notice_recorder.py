from fakes import FakeNoticeSource
from jarvia.commands._conversation import NoticeRecorder
from jarvia.session_board import BOARD_FOLDER_NAME, CardState, set_card
from jarvia.threads import THREADS_FOLDER_NAME, lines_of, threads


def texts_of(helper_folder, title):
    return [line.text for line in lines_of(helper_folder / THREADS_FOLDER_NAME, title, 20)]


def test_a_github_notice_goes_to_updates_and_a_wait_notice_to_its_session(tmp_path):
    set_card(tmp_path / BOARD_FOLDER_NAME, "alpha", CardState.WORKING)
    inbox, wait_watch, github = FakeNoticeSource([]), FakeNoticeSource([]), FakeNoticeSource([])
    recorder = NoticeRecorder(tmp_path, inbox, [github])

    recorder.record(github, "alpha: issue 1 needs you.")
    recorder.record(wait_watch, "Alpha is done.")
    recorder.record(wait_watch, "Nothing new.")

    assert texts_of(tmp_path, "updates") == ["alpha: issue 1 needs you."]
    assert texts_of(tmp_path, "session alpha") == ["Alpha is done."]
    assert texts_of(tmp_path, "general") == ["Nothing new."]


def test_an_inbox_notice_without_a_session_goes_to_updates(tmp_path):
    inbox = FakeNoticeSource([])
    recorder = NoticeRecorder(tmp_path, inbox, [])

    recorder.record(inbox, "Jarvia was updated.")

    assert texts_of(tmp_path, "updates") == ["Jarvia was updated."]


def test_a_notice_of_the_unfiled_inbox_goes_to_no_thread(tmp_path):
    set_card(tmp_path / BOARD_FOLDER_NAME, "alpha", CardState.IDLE)
    inbox, unfiled_inbox = FakeNoticeSource([]), FakeNoticeSource([])
    recorder = NoticeRecorder(tmp_path, inbox, [], unfiled_inbox)

    recorder.record(unfiled_inbox, "Connected to alpha, sir.")

    assert threads(tmp_path / THREADS_FOLDER_NAME) == []
