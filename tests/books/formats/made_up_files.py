"""Builders for tiny made-up books, written in each test."""

import zipfile

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

_LINE_HEIGHT = 14


def write_pdf(path, pages, outline=(), password=None, title=None, author=None):
    """`pages` is a list of pages, each a list of lines. `outline` holds (title, page index)."""
    writer = PdfWriter()
    for lines in pages:
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        contents = DecodedStreamObject()
        contents.set_data(_text_commands(lines))
        page[NameObject("/Contents")] = writer._add_object(contents)
    for outline_title, page_index in outline:
        writer.add_outline_item(title=outline_title, page_number=page_index)
    if title or author:
        writer.add_metadata({"/Title": title or "", "/Author": author or ""})
    if password is not None:
        writer.encrypt(user_password=password, owner_password=password, algorithm="RC4-128")
    with open(path, "wb") as file:
        writer.write(file)
    return path


def _text_commands(lines):
    commands = ["BT /F1 12 Tf 72 740 Td"]
    for index, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if index:
            commands.append(f"0 -{_LINE_HEIGHT} Td")
        commands.append(f"({escaped}) Tj")
    commands.append("ET")
    return " ".join(commands).encode("latin-1")


def write_zip(path, files):
    """`files` maps the names in the zip file to their text."""
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return path
