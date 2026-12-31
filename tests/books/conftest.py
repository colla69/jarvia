import zipfile
from dataclasses import dataclass, field

import pytest


@dataclass
class Page:
    """One content file of a made-up EPUB."""

    name: str
    body: str
    toc_title: str | None = None
    linear: bool = True
    body_type: str | None = None


@dataclass
class MadeUpEpub:
    title: str = "The Made-Up Voyage"
    author: str = "Ada Example"
    pages: list[Page] = field(default_factory=list)
    toc: str | None = "nav"
    guide: dict[str, str] = field(default_factory=dict)

    def write(self, path):
        with zipfile.ZipFile(path, "w") as epub:
            epub.writestr("mimetype", "application/epub+zip")
            epub.writestr("META-INF/container.xml", _CONTAINER)
            epub.writestr("OEBPS/content.opf", self._package_file())
            for page in self.pages:
                epub.writestr(f"OEBPS/text/{page.name}", _xhtml(page))
            if self.toc == "nav":
                epub.writestr("OEBPS/nav.xhtml", self._nav_file())
            if self.toc == "ncx":
                epub.writestr("OEBPS/toc.ncx", self._ncx_file())
        return path

    def _package_file(self):
        items = "".join(
            f'<item id="p{index}" href="text/{page.name}" media-type="application/xhtml+xml"/>'
            for index, page in enumerate(self.pages)
        )
        if self.toc == "nav":
            items += (
                '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" '
                'properties="nav"/>'
            )
        if self.toc == "ncx":
            items += '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
        spine_items = "".join(
            f'<itemref idref="p{index}" linear="{"yes" if page.linear else "no"}"/>'
            for index, page in enumerate(self.pages)
        )
        spine_toc = ' toc="ncx"' if self.toc == "ncx" else ""
        references = "".join(
            f'<reference type="{kind}" href="text/{name}"/>' for kind, name in self.guide.items()
        )
        return (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f"<dc:title>{self.title}</dc:title><dc:creator>{self.author}</dc:creator>"
            f"</metadata><manifest>{items}</manifest>"
            f"<spine{spine_toc}>{spine_items}</spine>"
            f"<guide>{references}</guide></package>"
        )

    def _nav_file(self):
        links = "".join(
            f'<li><a href="text/{page.name}#start">{page.toc_title}</a></li>'
            for page in self.pages
            if page.toc_title
        )
        return (
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
            '<body><nav epub:type="landmarks"><ol><li><a href="text/x.xhtml">Not this</a></li>'
            f'</ol></nav><nav epub:type="toc"><ol>{links}</ol></nav></body></html>'
        )

    def _ncx_file(self):
        points = "".join(
            f'<navPoint id="n{index}"><navLabel><text>{page.toc_title}</text></navLabel>'
            f'<content src="text/{page.name}"/></navPoint>'
            for index, page in enumerate(self.pages)
            if page.toc_title
        )
        return (
            '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
            f"<navMap>{points}</navMap></ncx>"
        )


_CONTAINER = (
    '<?xml version="1.0"?>'
    '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
    '<rootfiles><rootfile full-path="OEBPS/content.opf" '
    'media-type="application/oebps-package+xml"/></rootfiles></container>'
)


def _xhtml(page):
    body_type = f' epub:type="{page.body_type}"' if page.body_type else ""
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
        "<head><title>Head title</title><style>p { color: red; }</style></head>"
        f"<body{body_type}>{page.body}</body></html>"
    )


@pytest.fixture
def made_up_epub():
    return MadeUpEpub
