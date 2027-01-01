import pytest

from jarvia.shell_commands import UnclearCommand, split_command


@pytest.mark.parametrize(
    ("command", "expected_words"),
    [
        ("", []),
        ("ls -a", [["ls", "-a"]]),
        ("a; b && c || d | e & f\ng", [["a"], ["b"], ["c"], ["d"], ["e"], ["f"], ["g"]]),
        ("echo 'a; b' \"c && d\" e\\;f", [["echo", "a; b", "c && d", "e;f"]]),
        ("r''m \"x\"", [["rm", "x"]]),
        ("rm \\\n x", [["rm", "x"]]),
        ("ls # rm x\npwd", [["ls"], ["pwd"]]),
        ("echo a#b", [["echo", "a#b"]]),
        ("echo ''", [["echo", ""]]),
        ('echo "it\'s"', [["echo", "it's"]]),
    ],
)
def test_the_words_of_each_part(command, expected_words):
    assert [part.words for part in split_command(command)] == expected_words


def test_the_separators_and_texts():
    parts = split_command(" ls -a|wc -l ;pwd")

    assert [(part.separator, part.text) for part in parts] == [
        ("", "ls -a"),
        ("|", "wc -l"),
        (";", "pwd"),
    ]


@pytest.mark.parametrize(
    ("command", "written_files"),
    [
        ("echo a > b", ["b"]),
        ("echo a >b 2>&1", ["b"]),
        ("echo a >| b", ["b"]),
        ("echo a &> b", ["b"]),
        ("echo a 2> 'b c'", ["b c"]),
        ("echo a >> b", ["b"]),
        ("echo a &>> b", ["b"]),
        ("cat <> b", ["b"]),
        ("cat < b", []),
        ("cat <<< b", []),
        ("echo 'a > b'", []),
        ("echo a >&2", []),
    ],
)
def test_the_files_that_a_part_writes_into(command, written_files):
    [part] = split_command(command)

    assert part.written_files() == written_files


def test_a_number_before_a_redirection_is_no_word():
    [part] = split_command("rm a 2>b")

    assert part.words == ["rm", "a"]
    assert part.redirections == [(">", "b")]


def test_the_words_in_which_the_shell_replaces_something():
    [part] = split_command("""ls *.txt '*.md' "$x" "a*" {} b""")

    assert part.replaced_words == {"*.txt", "$x", "{}"}


def test_the_lines_of_a_here_document_are_no_commands():
    parts = split_command("cat >> a <<'EOF' && ls\nthe owner's; rm x\nEOF x\nEOF\npwd")

    assert [part.words for part in parts if part.words] == [["cat"], ["ls"], ["pwd"]]
    assert parts[0].here_documents == ["the owner's; rm x\nEOF x\n"]


@pytest.mark.parametrize(
    "command",
    ["echo 'a", 'echo "a', "echo $'\\x72m'", "cat <<EOF", "echo $((1<<2))\nrm x"],
)
def test_unclear_quotes_are_an_error(command):
    with pytest.raises(UnclearCommand):
        split_command(command)
