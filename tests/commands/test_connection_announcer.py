from jarvia.commands._conversation import ConnectionAnnouncer
from jarvia.connection import Connection
from jarvia.session_board import CardState, remove_card, set_card


class FakeTimer:
    def __init__(self, seconds, action):
        self.seconds = seconds
        self.action = action
        self.cancelled = False

    def cancel(self):
        self.cancelled = True


class FakeTimers:
    """Keeps each timer instead of running it, so a test decides when the connection settled."""

    def __init__(self):
        self.started = []

    def start(self, seconds, action):
        timer = FakeTimer(seconds, action)
        self.started.append(timer)
        return timer

    @property
    def cancels(self):
        return sum(1 for timer in self.started if timer.cancelled)


def inbox_texts(helper):
    return [path.read_text() for path in sorted((helper / "notices-unfiled").glob("*.txt"))]


def announcer_for(helper, timers=None):
    timers = timers or FakeTimers()
    return ConnectionAnnouncer(helper, "boss", start_timer=timers.start)


def connection_with(announcer):
    connection = Connection()
    connection.on_changed(announcer.announce)
    return connection


def test_connecting_puts_the_sentence_into_the_inbox(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    announcer = announcer_for(tmp_path)
    connection = connection_with(announcer)

    connection.connect("alpha")
    announcer.announce_settled()

    assert inbox_texts(tmp_path) == ["Connected to alpha, boss."]


def test_going_back_puts_the_sentence_into_the_inbox(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    announcer = announcer_for(tmp_path)
    connection = connection_with(announcer)
    connection.connect("alpha")
    announcer.announce_settled()

    connection.back()
    announcer.announce_settled()

    assert inbox_texts(tmp_path) == ["Connected to alpha, boss.", "Back with me, boss."]


def test_a_change_in_the_window_writes_no_sentence(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    timers = FakeTimers()
    announcer = announcer_for(tmp_path, timers)
    connection = connection_with(announcer)

    connection.connect("alpha", said_by_owner_in_window=True)
    connection.back(said_by_owner_in_window=True)
    announcer.announce_settled()

    assert inbox_texts(tmp_path) == []
    assert timers.started == []


def test_a_wish_of_the_helper_after_a_click_in_the_window_is_said(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    announcer = announcer_for(tmp_path)
    connection = connection_with(announcer)
    connection.connect("alpha", said_by_owner_in_window=True)

    connection.back()
    announcer.announce_settled()

    assert inbox_texts(tmp_path) == ["Back with me, boss."]


def test_a_click_in_the_window_stops_a_sentence_that_waits(tmp_path):
    timers = FakeTimers()
    announcer = announcer_for(tmp_path, timers)
    connection = connection_with(announcer)

    connection.connect("alpha")
    connection.connect("beta", said_by_owner_in_window=True)

    assert timers.started[0].cancelled
    assert len(timers.started) == 1


def test_a_session_that_left_the_board_is_named(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    announcer = announcer_for(tmp_path)
    connection = connection_with(announcer)
    connection.connect("alpha")
    announcer.announce_settled()
    remove_card(tmp_path / "board", "alpha")

    connection.back()
    announcer.announce_settled()

    assert inbox_texts(tmp_path)[-1] == "alpha is gone. Back with me, boss."


def test_an_announcer_that_starts_late_still_names_the_gone_session(tmp_path):
    connection = Connection()
    connection.connect("alpha")
    announcer = announcer_for(tmp_path)
    connection.on_changed(announcer.announce)
    announcer.start_from(connection.connected_to)

    connection.back()
    announcer.announce_settled()

    assert inbox_texts(tmp_path) == ["alpha is gone. Back with me, boss."]


def test_the_sentence_names_the_session(tmp_path):
    announcer = announcer_for(tmp_path)

    announcer.announce("beta")
    announcer.announce_settled()

    assert inbox_texts(tmp_path) == ["Connected to beta, boss."]


def test_an_underscore_in_the_session_name_is_spoken_as_a_space(tmp_path):
    announcer = announcer_for(tmp_path)

    announcer.announce("_my_project_")
    announcer.announce_settled()

    assert inbox_texts(tmp_path) == ["Connected to my project, boss."]


def test_a_change_writes_nothing_before_it_has_settled(tmp_path):
    announcer = announcer_for(tmp_path)

    announcer.announce("alpha")

    assert inbox_texts(tmp_path) == []


def test_of_several_quick_changes_only_the_last_is_said(tmp_path):
    timers = FakeTimers()
    announcer = announcer_for(tmp_path, timers)

    announcer.announce("alpha")
    announcer.announce("beta")
    announcer.announce("gamma")
    timers.started[-1].action()

    assert inbox_texts(tmp_path) == ["Connected to gamma, boss."]


def test_a_quick_connect_and_back_says_nothing(tmp_path):
    announcer = announcer_for(tmp_path)

    announcer.announce("alpha")
    announcer.announce(None)
    announcer.announce_settled()

    assert inbox_texts(tmp_path) == []


def test_a_new_change_cancels_the_waiting_timer(tmp_path):
    timers = FakeTimers()
    announcer = announcer_for(tmp_path, timers)

    announcer.announce("alpha")
    announcer.announce("beta")

    assert timers.started[0].cancelled
    assert not timers.started[1].cancelled
    assert timers.started[1].seconds == 1.5


def test_stop_cancels_the_waiting_timer(tmp_path):
    timers = FakeTimers()
    announcer = announcer_for(tmp_path, timers)
    announcer.announce("alpha")

    announcer.stop()

    assert timers.cancels == 1
