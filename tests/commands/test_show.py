from jarvia.cli import main


def test_show_brings_the_running_window_to_the_front(desk, capsys):
    desk.another_jarvia_runs = True

    assert main(["show"]) == 0

    assert desk.show_requests == 1
    assert capsys.readouterr() == ("", "")


def test_show_without_a_running_jarvia_says_how_to_start_it_and_fails(desk, capsys):
    assert main(["show"]) == 1

    assert capsys.readouterr() == ("", "Jarvia is not running. Start it with: jarvia run\n")
