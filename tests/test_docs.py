"""The README and the pages under `docs/` stay short, linked and complete."""

import re
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
README = REPOSITORY / "README.md"
DOCS = REPOSITORY / "docs"
FEATURES = DOCS / "features"
FEATURE_INDEX = FEATURES / "README.md"

LONGEST_README_IN_LINES = 100
# A markdown link: [text](target). The target ends at a space or at the closing bracket.
LINK_PATTERN = re.compile(r"\[[^\]]*\]\(([^)\s]+)[^)]*\)")
LINK_PREFIXES_TO_SKIP = ("http", "#", "mailto:")


def test_the_readme_is_at_most_100_lines():
    line_count = len(README.read_text(encoding="utf-8").splitlines())

    assert line_count <= LONGEST_README_IN_LINES


def test_every_relative_link_in_the_docs_leads_to_a_file():
    broken_links = []
    for page in [README, *sorted(DOCS.rglob("*.md"))]:
        for target in relative_link_targets(page):
            if not (page.parent / target).exists():
                broken_links.append(f"{page.relative_to(REPOSITORY)}: {target}")

    assert broken_links == []


def test_every_feature_page_has_a_row_in_the_index():
    linked_pages = set(relative_link_targets(FEATURE_INDEX))
    unlisted_pages = [page.name for page in feature_pages() if page.name not in linked_pages]

    assert unlisted_pages == []


def test_every_feature_page_says_how_to_try_it_and_what_it_cannot_do():
    pages_without_the_headings = []
    for page in feature_pages():
        headings = page.read_text(encoding="utf-8").splitlines()
        if "## Try it" not in headings or "## What it cannot do" not in headings:
            pages_without_the_headings.append(page.name)

    assert pages_without_the_headings == []


def test_the_readme_links_the_feature_index():
    assert "docs/features/README.md" in relative_link_targets(README)


def feature_pages() -> list[Path]:
    return [page for page in sorted(FEATURES.glob("*.md")) if page != FEATURE_INDEX]


def relative_link_targets(page: Path) -> list[str]:
    """Each link target of the page that points into the repository, without its `#part`."""
    targets = []
    for target in LINK_PATTERN.findall(page.read_text(encoding="utf-8")):
        if target.startswith(LINK_PREFIXES_TO_SKIP):
            continue
        targets.append(target.split("#", 1)[0])
    return targets
