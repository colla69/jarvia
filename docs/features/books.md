# Books

Jarvia knows the owner's library of books. It finds the books, opens them, and cuts them
into chapters and sentences. Reading them aloud comes later.

## Setting it up

In `config.toml` of the helper folder:

```toml
[library]
folder = "~/Books"
```

Without a folder, Jarvia knows no books.

## What counts as a book

Every `.epub` and `.txt` file under the folder, at any depth. Hidden files and folders, whose
name starts with a dot, are left out. Every other file is ignored.

- **EPUB**: the title and the author come from the package file. The chapters follow its
  reading order, and their titles come from the table of contents. A page without an entry
  there takes its first heading. Pages that the EPUB marks as the copyright page or the
  table of contents are skipped, and so are pages outside the reading order, such as a
  cover.
- **Text file**: the title is the file name. The author comes from a line `Author: ...` near
  the top, as in a Project Gutenberg file. A line such as `Chapter 3`, `CHAPTER III.`,
  `Part One`, `Prologue` or a lone Roman number starts a chapter.

The text is cleaned for speech: no markup, no footnote markers, no page numbers, words that
were broken at a line end joined again, and no extra whitespace. An abbreviation such as "Dr."
or "e.g." does not end a sentence.

A file that cannot be read is skipped, and its name goes to the log.

## The index

The list of books is kept in `library-index.json` in the helper folder, with the size and
the change time of each file. Only a new or changed file is read again. Deleting the index
is safe: the next command reads every book once more.

## Commands

All three only read.

| Command | What it prints |
|---|---|
| `jarvia book list [--author WORDS]` | Up to 30 books, then the count |
| `jarvia book find WORDS` | Up to 10 books whose title and author hold all the words |
| `jarvia book chapters WORDS` | The chapters of the book that fits best |

A search ignores case and accents. A title that starts with the words comes first.

## Try it

Set `library.folder`, start Jarvia, and ask "do I have anything by" and an author.
