import pytest

from jarvia.cli import main


@pytest.fixture
def library_folder(tmp_path, monkeypatch):
    """A helper folder whose settings name a library with three made-up books."""
    helper = tmp_path / "helper"
    helper.mkdir()
    monkeypatch.setenv("JARVIA_HOME", str(helper))
    books = tmp_path / "Books"
    (books / "shelf").mkdir(parents=True)
    (books / "Sea Songs.txt").write_text("Author: Ada Example\n\nChapter 1\n\nWaves.\n")
    (books / "shelf" / "Sea Stories.txt").write_text(
        "Author: Bea Sample\n\nChapter 1: Calm\n\nQuiet.\n\nChapter 2: Storm\n\nLoud.\n"
    )
    (books / "Mountains.txt").write_text("Author: Ada Example\n\nHigh.\n")
    (helper / "config.toml").write_text(f'[library]\nfolder = "{books}"\n')
    return books


def test_book_list_names_the_books_and_counts_them(library_folder, capsys):
    assert main(["book", "list"]) == 0

    assert capsys.readouterr().out.splitlines() == [
        "Mountains by Ada Example",
        "Sea Songs by Ada Example",
        "Sea Stories by Bea Sample",
        "3 books.",
    ]
    assert (library_folder.parent / "helper" / "library-index.json").is_file()


def test_book_list_says_which_books_are_comics(library_folder, capsys):
    (library_folder / "Made-Up Heroes.cbz").write_bytes(b"never opened")

    assert main(["book", "list"]) == 0

    assert "Made-Up Heroes, a comic, which I cannot read aloud" in capsys.readouterr().out


def test_opening_a_book_without_calibre_says_what_is_needed(library_folder, capsys, monkeypatch):
    monkeypatch.setattr("jarvia.books.converted.find_ebook_convert", lambda: None)
    (library_folder / "Old Lore.lit").write_bytes(b"made up")

    assert main(["book", "chapters", "old", "lore"]) == 1

    assert capsys.readouterr().err == (
        "I need Calibre to read this format. Install it, and I can.\n"
    )


def test_book_list_by_author(library_folder, capsys):
    assert main(["book", "list", "--author", "ada"]) == 0

    assert capsys.readouterr().out == (
        "Mountains by Ada Example\nSea Songs by Ada Example\n2 books.\n"
    )


def test_book_list_shows_at_most_thirty_books(library_folder, capsys):
    for number in range(40):
        (library_folder / f"Made-Up {number:02}.txt").write_text("x")

    assert main(["book", "list"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 31
    assert lines[-1] == "30 of 43 books shown."


def test_book_find_shows_at_most_ten_books(library_folder, capsys):
    for number in range(12):
        (library_folder / f"Sea {number:02}.txt").write_text("x")

    assert main(["book", "find", "sea"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 11
    assert lines[-1] == "10 of 14 books shown."


def test_book_find_says_when_nothing_matches(library_folder, capsys):
    assert main(["book", "find", "desert"]) == 0

    assert capsys.readouterr().out == "No book matches desert.\n"


def test_book_chapters_names_the_chapters_of_the_best_match(library_folder, capsys):
    assert main(["book", "chapters", "sea", "stories"]) == 0

    assert capsys.readouterr().out == (
        "Sea Stories by Bea Sample: 3 chapters.\n1. (no title)\n2. Chapter 1: Calm\n"
        "3. Chapter 2: Storm\n"
    )


def test_without_a_library_folder_the_command_says_how_to_set_one(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text("[library]\n")

    assert main(["book", "list"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    config_file = tmp_path / "config.toml"
    assert output.err == f"No library folder is set. Set library.folder in {config_file}.\n"


def test_a_missing_library_folder_is_named(library_folder, capsys):
    library_folder.rename(library_folder.with_name("Gone"))

    assert main(["book", "find", "sea"]) == 1

    assert capsys.readouterr().err == f"The library folder {library_folder} does not exist.\n"
