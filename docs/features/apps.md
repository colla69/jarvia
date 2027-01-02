# The programs

Jarvia can read the programs of your desktop by name and press a button, a list item or a tab in
them, without a picture of the screen. It works in the programs that you already have open, such
as System Settings, the terminal or the system monitor. It is much quicker than
[the screen](screen.md), which stays the fallback. For web pages, see [the browser](browser.md).

## How it works

On Linux, most programs show their buttons, lists and fields by name through AT-SPI, the
interface that screen readers use, without any change to them. `jarvia app` asks for them through
the Python of the system, `/usr/bin/python3`, as `jarvia browser` does. The helper runs these
actions through the skill `apps`; you can run them yourself too.

| Command | What it does |
|---|---|
| `jarvia app list` | Prints one line for each program that can be read: its name and the titles of its windows |
| `jarvia app read PROGRAM [WORDS]` | Prints one line for each item that shows in the program: number, role and name. With words, only the items whose name holds all of them. At most 150 lines |
| `jarvia app press NUMBER` | Presses the item, then prints the title of the window |
| `jarvia app type NUMBER TEXT` | Puts the cursor into the field and writes the text, as `jarvia screen type` does |

- **PROGRAM** is a part of the name of the program or of one of its window titles, in any case.
  If it fits several programs, Jarvia prints them and reads none. If it fits none, it says
  "I cannot read a program with the name PROGRAM. Use the screen."
- **The numbers** belong to the last `read`. Jarvia keeps that list in `screen/app-items.json` in
  the helper folder, readable only by you, apart from the list of the browser.
- **An item that cannot be pressed** ends with `(no press)`. The helper uses the screen for it.
- **A changed window** is noticed: before a press, Jarvia checks that the item at that place still
  has the same role and name. If not, it says "The window has changed. Read it again."
- **Fields** keep their content to themselves: Jarvia lists a field by its name, never by what is
  written in it. A password field is listed as `password`, and `type` refuses it.
- **A terminal** is refused by `type`: it says "Use jarvia screen type --terminal for a terminal.",
  because the guard judges only that command as a command line.
- **Jarvia's own window** is never listed, so the helper never presses its mute or delete buttons.
- **The stop key** of [the screen](screen.md#the-stop-key) stops these actions too.

## Programs built on Electron

A program built on Electron, such as many chat programs and editors, shows its items only when it
is started with `--force-renderer-accessibility`, as a browser does. Add it to the command of the
program's start menu entry, for example in Plasma: right-click the entry, "Edit Application", and
append the option to the arguments. Then close the program and start it again. Jarvia never
changes the start options of a program itself.

You also need the packages `python-gobject` and `at-spi2-core`, for the Python of the system.

## Try it

1. Open System Settings.
2. Run `jarvia app list`. It prints one line for each program with a window, System Settings
   among them. Jarvia's own window is not in the list.
3. Run `jarvia app read settings`. Within two seconds, it prints the buttons and pages of System
   Settings, each with a number.
4. Run `jarvia app press` with the number of a page in the list on the left, such as the one for
   the display. System Settings opens that page.
5. Run `jarvia app read` with a part of a name that several programs hold. It prints those
   programs and presses nothing.
6. Run `jarvia app read nothing-like-this`. It says that it cannot read such a program and points
   to the screen.
7. Read the terminal with `jarvia app read konsole` and try `jarvia app type` on one of its items.
   It points to `jarvia screen type --terminal`.
8. Run `jarvia screen stop`, then `jarvia app list`. It says that the owner stopped the screen
   work. Run `jarvia screen start` to go on.
9. Start Jarvia and say "open the display page in the settings". The helper does it without taking
   a picture of the screen.
10. Open a game or a drawing program and ask for a step in it. The helper does it through the
    screen instead.

## What it cannot do

- It works only on Linux. On macOS, `jarvia app` says that it cannot read the programs there yet.
- A program can show no items, or items without names, such as a game, a drawing area or a
  picture. The helper then uses the screen for that step.
- A program built on Electron needs the start option `--force-renderer-accessibility`, which you
  add yourself.
- It cannot set the text of a field directly. It puts the cursor there and pastes the text, so the
  window must be in front, and the text passes through the clipboard.
- It cannot drag, or move or resize a window.
- What it reads goes to Claude, as everything that the helper reads: the names of your programs,
  the titles of their windows and the names of their items.
- Pressing follows the same rules as the screen: the rules against paying, sending and deleting
  are rules of the skill, which the helper follows, and not a lock.
