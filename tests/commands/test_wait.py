from jarvia.cli import main
from jarvia.waits import open_waits


def test_wait_start_starts_a_wait(config_path, tmp_path, capsys):
    assert main(["wait", "start", "alpha", "one"]) == 0

    assert capsys.readouterr().out == "Waiting for alpha one.\n"
    assert [wait.session_name for wait in open_waits(tmp_path / "waits")] == ["alpha one"]


def test_wait_end_ends_the_wait(config_path, tmp_path, capsys):
    main(["wait", "start", "alpha"])
    capsys.readouterr()

    assert main(["wait", "end", "alpha"]) == 0

    assert capsys.readouterr().out == "No longer waiting for alpha.\n"
    assert open_waits(tmp_path / "waits") == []


def test_wait_list_prints_one_line_for_each_wait(config_path, capsys):
    main(["wait", "start", "alpha"])
    main(["wait", "start", "beta"])
    capsys.readouterr()

    assert main(["wait", "list"]) == 0

    assert capsys.readouterr().out == (
        "Waiting for alpha, less than 1 min\nWaiting for beta, less than 1 min\n"
    )


def test_wait_list_without_a_wait(config_path, capsys):
    assert main(["wait", "list"]) == 0

    assert capsys.readouterr().out == "Jarvia waits for no session.\n"


def test_wait_with_a_wrong_config_fails_with_one_line(config_path, capsys):
    config_path.write_text("[brain\n")

    assert main(["wait", "start", "alpha"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.count("\n") == 1
