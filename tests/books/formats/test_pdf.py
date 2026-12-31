import pytest

from jarvia.books.book import PROTECTED_BOOK, SCANNED_BOOK, UnreadableBook
from jarvia.books.formats.pdf import PdfFormat

from .made_up_files import write_pdf

FILLER = "The quiet sea rolled on under a grey and patient sky all day."
WORDS = "alder birch cedar dogwood elm fir ginkgo hazel ivy juniper larch maple oak pine"
WORDS = WORDS.split()


def filler(number):
    """A line that differs on each page, so that it is no header or footer."""
    return f"The {WORDS[number % len(WORDS)]} tree stood by the {WORDS[number // len(WORDS)]}."


def page_of_book(number, *lines):
    return ["The Made-Up Voyage", *lines, filler(number), str(number)]


def test_the_details_come_from_the_metadata_or_the_file_name(tmp_path):
    with_metadata = write_pdf(
        tmp_path / "a.pdf", [[FILLER]], title="Sea Tales", author="Ada Example"
    )
    without_metadata = write_pdf(tmp_path / "Plain Name.pdf", [[FILLER]])

    assert PdfFormat().read_details(with_metadata).title == "Sea Tales"
    assert PdfFormat().read_details(with_metadata).author == "Ada Example"
    assert PdfFormat().read_details(without_metadata).title == "Plain Name"


def test_the_outline_names_the_chapters(tmp_path):
    pages = [
        page_of_book(1, "Preface text that comes first.", FILLER, FILLER),
        page_of_book(2, "It was a dark and wind-", "ing night.", FILLER),
        page_of_book(3, "More of the night.", FILLER),
        page_of_book(4, "Then the day came.", FILLER),
    ]
    path = write_pdf(tmp_path / "voyage.pdf", pages, outline=[("Night", 1), ("Day", 3)])

    preface, night, day = PdfFormat().read_chapters(path)

    assert [preface.title, night.title, day.title] == ["", "Night", "Day"]
    assert night.sentences()[0] == "It was a dark and winding night."
    assert night.sentences()[3] == "More of the night."
    assert day.sentences()[0] == "Then the day came."


def test_headers_footers_and_page_numbers_that_repeat_are_removed(tmp_path):
    pages = [page_of_book(number, FILLER) for number in range(1, 5)]
    path = write_pdf(tmp_path / "voyage.pdf", pages)

    (chapter,) = PdfFormat().read_chapters(path)

    assert chapter.sentences() == [
        sentence for number in range(1, 5) for sentence in (FILLER, filler(number))
    ]


@pytest.mark.parametrize("position", ["top", "bottom"])
def test_a_page_number_between_the_running_title_and_the_text_is_removed(tmp_path, position):
    def lines_of(number):
        if position == "top":
            return ["The Made-Up Voyage", str(number), filler(number), FILLER, filler(number)]
        return [filler(number), FILLER, filler(number), str(number), "The Made-Up Voyage"]

    path = write_pdf(tmp_path / "voyage.pdf", [lines_of(number) for number in range(11, 15)])

    (chapter,) = PdfFormat().read_chapters(path)

    assert chapter.sentences() == [
        sentence
        for number in range(11, 15)
        for sentence in (filler(number), FILLER, filler(number))
    ]


def test_without_outline_each_twenty_pages_are_a_chapter(tmp_path):
    pages = [[filler(number), FILLER] for number in range(1, 46)]
    path = write_pdf(tmp_path / "long.pdf", pages)

    chapters = PdfFormat().read_chapters(path)

    assert [chapter.title for chapter in chapters] == [
        "Pages 1 to 20",
        "Pages 21 to 40",
        "Pages 41 to 45",
    ]


def test_a_pdf_with_almost_no_text_is_a_scan(tmp_path):
    path = write_pdf(tmp_path / "scan.pdf", [["7"], ["A few words."], []] * 7)

    with pytest.raises(UnreadableBook, match=SCANNED_BOOK):
        PdfFormat().read_chapters(path)


def test_a_pdf_with_a_password_is_copy_protected(tmp_path):
    path = write_pdf(tmp_path / "locked.pdf", [[FILLER] * 20], password="made-up secret")

    assert PdfFormat().read_details(path).title == "locked"
    with pytest.raises(UnreadableBook, match=PROTECTED_BOOK):
        PdfFormat().read_chapters(path)


@pytest.mark.parametrize("algorithm", ["AES-128", "AES-256"])
def test_a_pdf_that_only_forbids_copying_is_read(tmp_path, algorithm):
    path = write_pdf(
        tmp_path / "shop.pdf",
        [[FILLER] * 20],
        owner_password="made-up owner secret",
        algorithm=algorithm,
    )

    (chapter,) = PdfFormat().read_chapters(path)

    assert FILLER in chapter.paragraphs[0]


def test_a_broken_pdf_is_unreadable(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.7 nothing else")

    with pytest.raises(UnreadableBook):
        PdfFormat().read_details(path)
