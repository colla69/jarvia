# The browser

Jarvia can read the open tabs of your browser by name and press a button, a link or a tab in
them, without a picture of the screen. It works in the tabs that you already have open, on any
site. It is much quicker than [the screen](screen.md), which stays the fallback.

## How it works

On Linux, a browser can show its tabs, buttons, links and fields by name through AT-SPI, the
interface that screen readers use. `jarvia browser` asks for them through the Python of the
system, `/usr/bin/python3`, because the Python of Jarvia has no `gi`. The helper runs these
actions through the skill `browser`; you can run them yourself too.

| Command | What it does |
|---|---|
| `jarvia browser tabs` | Prints one line for each tab: its number, its title, and `(open)` for the selected one |
| `jarvia browser tab NUMBER` | Selects that tab |
| `jarvia browser read [WORDS]` | Prints one line for each item that shows in the page: number, role and name. With words, only the items whose name holds all of them. At most 150 lines |
| `jarvia browser press NUMBER` | Presses the item, then prints the title of the window |
| `jarvia browser type NUMBER TEXT` | Puts the cursor into the field and writes the text, as `jarvia screen type` does |

- **The numbers** belong to the last `tabs` or `read`. Jarvia keeps that list in
  `screen/browser-items.json` in the helper folder, readable only by you.
- **A changed page** is noticed: before a press, Jarvia checks that the item at that place still
  has the same role and name. If not, it says "The page has changed. Read it again."
- **Fields** keep their content to themselves: Jarvia lists a field by its name, never by what is
  written in it. A password field is listed as `password`, and `type` refuses it.
- **The stop key** of [the screen](screen.md#the-stop-key) stops the browser actions too.
- **The fallback**: when `jarvia browser` fails, does not list the item, or a press changed
  nothing, the helper does that one step through the screen, without asking you first.

## The start option of the browser

A browser based on Chromium shows the content of its pages only when it is started with
`--force-renderer-accessibility`. Add it to the command of the browser's start menu entry, for
example in Plasma: right-click the entry, "Edit Application", and append the option to the
arguments. Then close every window of the browser and start it again. Jarvia never changes the
start options of your browser itself.

You also need the packages `python-gobject` and `at-spi2-core`, for the Python of the system.
Many desktops bring both along.

## Try it

1. Start the browser with `--force-renderer-accessibility`, and open two tabs, one with a video.
2. Run `jarvia browser tabs`. It prints one line for each tab, and the selected one ends with
   `(open)`.
3. Run `jarvia browser tab` with the number of the other tab. The browser switches to it at once.
4. Run `jarvia browser read`. It prints the buttons, links and fields of the page. Run
   `jarvia browser read play` in the tab with the video. It prints only the matching items.
5. Run `jarvia browser press` with the number of the play button. The video starts, and the
   line shows the title of the window.
6. Run `jarvia browser read search`, then `jarvia browser type NUMBER "a made-up song"` with the
   number of the search field. The text appears in the field.
7. Open a login page, read it and try `jarvia browser type` on the password field. It says
   "Jarvia types no password. The owner types it."
8. Run `jarvia screen stop`, then `jarvia browser tabs`. It says that the owner stopped the screen
   work. Run `jarvia screen start` to go on.
9. Close the browser and start it without the option. `jarvia browser tabs` says that the browser
   does not show its pages, and names the option.
10. Start Jarvia and say "play the video in the other tab". The helper does it without taking a
    picture of the screen, when the play button has a name.
11. Without the option, say the same. The helper does the work through the screen instead.

## What it cannot do

- It works only on Linux. On macOS, `jarvia browser` says that it cannot read the browser there
  yet.
- The browser needs the start option `--force-renderer-accessibility`. It costs the browser some
  memory and speed.
- A picture, a canvas or a button without a name is not in the list. The helper then uses the
  screen for that step.
- Only the page of the selected tab can be read. The other tabs show only their titles.
- It cannot set the text of a field directly. It puts the cursor there and pastes the text, so the
  window of the browser must be in front, and the text passes through the clipboard.
- What it reads goes to Claude, as everything that the helper reads: the titles of all your
  tabs, and the names of the items of the open page.
- Pressing follows the same rules as the screen: the rules against paying, sending and deleting
  are rules of the skill, which the helper follows, and not a lock.
