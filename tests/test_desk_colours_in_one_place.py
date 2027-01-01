import re
from pathlib import Path

DESK_FOLDER = Path(__file__).parent.parent / "src" / "jarvia" / "desk"
HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{6}\b")


def test_no_file_in_desk_but_style_names_a_colour() -> None:
    files_with_colours = [
        path.name
        for path in DESK_FOLDER.glob("*.py")
        if path.name != "style.py" and HEX_COLOUR.search(path.read_text())
    ]

    assert files_with_colours == []
