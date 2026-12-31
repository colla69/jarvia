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

Set `library.folder`, start Jarvia, and ask "do I have anything by" and an author.

Then say "read" and a title, "pause", "back 2 sentences", "next chapter", "where are we" and
"stop". Restart Jarvia and say "continue reading".
