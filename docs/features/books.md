# Books

Jarvia knows the owner's library of books. It finds the books, opens them, and cuts them
into chapters and sentences. It reads a book aloud and remembers the place in every book.
Until Jarvia has a voice, it shows each sentence as text at the speed of a voice.

## Setting it up

In `config.toml` of the helper folder:

```toml
[library]
folder = "~/Books"
```

Without a folder, Jarvia knows no books.

## What counts as a book

Every file in one of the formats below, under the folder, at any depth. Hidden files and
folders, whose name starts with a dot, are left out. Every other file is ignored.

| Format | Extensions | Title and author | Chapters |
|---|---|---|---|
| EPUB | `.epub` | The package file | The reading order, titles from the table of contents |
| Kindle | `.mobi`, `.azw`, `.azw3`, `.prc` | The header of the file | Unpacked with the `mobi` package, then read as EPUB, HTML or PDF |
| FictionBook | `.fb2`, `.fb2.zip` | The title info | Each section of the first body |
| HTML | `.html`, `.htm`, `.xhtml` | `<title>` and `<meta name="author">` | Each `h1` and `h2` |
| Word | `.docx` | The document properties | Each paragraph in the style "Heading 1" or "Heading 2" |
| OpenDocument | `.odt` | The document properties | Each heading of level 1 or 2 |
| Plain text | `.txt`, `.text` | The file name, and a line `Author: ...` | A line such as `Chapter 3`, `CHAPTER III.`, `Part One`, `Prologue` or a lone Roman number |
| Markdown | `.md` | As plain text | Each `#` and `##` heading; the marks are removed |
| Rich text | `.rtf` | The info group, else the file name | One chapter, unless a line looks like a chapter heading as in plain text |
| PDF | `.pdf` | The metadata, else the file name | The top entries of the outline, else one chapter per 20 pages, named "Pages 1 to 20" |
| Comic | `.cbz`, `.cbr` | The file name | None: listed as "a comic, which I cannot read aloud", never opened |
| Through Calibre | `.djvu`, `.lit`, `.lrf`, `.pdb`, `.chm`, `.kfx`, `.doc`, `.snb`, `.tcr` | The file name | Converted to EPUB once, then read as EPUB |

- **EPUB**: a page without an entry in the table of contents takes its first heading. Pages
  that the EPUB marks as the copyright page or the table of contents are skipped, and so are
  pages outside the reading order, such as a cover.
- **PDF**: a line that repeats at the top or the bottom of most pages, such as the book title
  or a page number, is removed. A PDF does not mark its paragraphs, so each chapter is read
  as one stream of sentences.
- **Through Calibre**: when Calibre's `ebook-convert` command is on the machine, the first
  "read" converts the book into `converted-books/` in the helper folder, which git ignores.
  A conversion may take up to five minutes. Without Calibre, the book is listed, and opening
  it says: "I need Calibre to read this format. Install it, and I can."

### Books that cannot be read

- **Copy protection**: Jarvia says "This book is copy protected, so I cannot read it." and
  never tries to remove the protection. A PDF that only forbids printing or copying opens
  with an empty password, as in any viewer; a PDF that asks for a password stays closed.
- **Scans**: a PDF or DjVu whose first 20 pages give fewer than 200 characters holds only
  pictures of pages. Jarvia says "This book is a scan without text, so I cannot read it yet."

### The same book in several formats

A book with the same title and author in several formats is listed once. Jarvia opens the
best one, in this order: EPUB, Kindle, FictionBook, HTML, Word, OpenDocument, plain text and
Markdown, rich text, PDF, through Calibre. A file without an author, such as a book that goes
through Calibre and is named after its file, counts as the same book as any file with its
title. Two files in the same format both stay, as they can be two books, such as two files
called "Notes".

### A new format

A new format is a new module in `src/jarvia/books/formats/` with `EXTENSIONS` and
`BOOK_FORMAT`, a class with `extensions`, `preference`, `read_details` and `read_chapters`.
The library finds it without a list. A module whose name starts with `_` holds shared code.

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

## Reading aloud

`jarvia chat` and `jarvia run` read a book when `library.folder` is set. They obey these
commands at once, without asking the helper. Say the command alone. Case and punctuation do not
matter, and you can add "please".

| Say | What Jarvia does |
|---|---|
| `read <title>`, `read me <title>` | Starts at the bookmark of the book, or at its beginning. If several books match, it asks which one |
| `continue reading`, `go on`, `resume`, `continue` | Goes on with the last book |
| `pause`, `wait`, `hold on` | Pauses |
| `stop`, `stop reading`, `that's enough` | Stops |
| `back`, `go back`, `again`, `repeat that` | Repeats the last sentence |
| `back 2 sentences`, `go back two sentences`, `two sentences back` | Goes back that far. Words work up to twenty |
| `back a paragraph`, `last paragraph again` | Goes to the start of the paragraph before |
| `skip`, `next sentence`, `skip 3 sentences` | Goes to the next sentence at once, or that many ahead |
| `next chapter`, `previous chapter`, `chapter 3` | Goes to the start of that chapter |
| `start of the chapter`, `restart the chapter` | Goes to the start of this chapter |
| `start over`, `from the beginning` | Goes to the start of the book, after a yes |
| `where are we`, `where am I` | Says the title, the chapter and how much of the chapter is read |
| `what are we reading` | Says the title and the author |
| `how long is this chapter`, `how much is left` | Says about how many minutes of the chapter are left |
| `bookmark this`, `remember this place` | Keeps a mark with the date |
| `go to my bookmark` | Goes to the newest mark |
| `read slower`, `read faster` | Keeps the speed for the later voice. It has no effect on text |

While no book is read or paused, only `read ...`, `read slower`, `read faster` and
`continue reading` are commands. Everything else goes to the helper, so "stop" can mean
something else then. With a library, a request that starts with "read" always means a book.

`chapter 3` means the chapter with that number in its title. If no title has the number, it
means the third chapter of the book. Text without a title, such as a licence page, does not count.

The reading pauses by itself when you say anything, and while Jarvia answers or gives a notice.
It goes on three seconds after the answer or the notice.

Jarvia looks for new books when it starts. A book that you add later is found at the next start.

## The bookmarks

The places are in `bookmarks.json` in the helper folder. Jarvia writes the file after every
tenth sentence and at every pause and stop. After a break of more than one hour, the reading
starts two sentences earlier. If the file is damaged or Jarvia cannot read it, Jarvia renames
it to `bookmarks.json.broken` and starts a new one.

## Try it

1. Set `library.folder` to a folder with a few books in different formats, and start Jarvia.
2. Ask "do I have anything by" and an author. The helper names the books of that author.
3. Run `jarvia book list`. It prints up to 30 books and the count. Run `jarvia book chapters`
   with words of one title. It prints the chapters of that book.
4. Say "read" and a title. Jarvia starts at the beginning and reads one sentence after the
   other.
5. Say "pause", then "back 2 sentences", then "continue reading". Jarvia goes on two sentences
   earlier.
6. Say "next chapter", then "where are we". Jarvia names the title, the chapter and how much of
   it is read.
7. Say "stop", restart Jarvia and say "continue reading". Jarvia goes on where it stopped.

## What it cannot do

- It cannot read a comic, a copy-protected book or a scan without text.
- It needs Calibre for DjVu, LIT, DOC and the other formats in the row "Through Calibre".
- It finds a book that you add only at its next start.
- It does not know the paragraphs of a PDF.
- While no book is read or paused, "stop", "pause" and "back" go to the helper.
