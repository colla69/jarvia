# The screen

Jarvia can see the screen and use the pointer and the keyboard, as a person would. The helper
takes a picture of the screen, does one action, and looks again, until the work is done. It is
for the things that no command reaches: a button in an app, a form in a window. A web page goes
through [the browser](browser.md) first, and another program through [the programs](apps.md),
which are quicker. The screen does only the step that they cannot do.

## How it works

`jarvia screen` has these actions. The helper runs them through the skill `screen`; you can run
them yourself too.

| Command | What it does |
|---|---|
| `jarvia screen look [SCREEN]` | Saves a picture of each screen, or of one, and prints the file of each |
| `jarvia screen click SCREEN X Y` | Clicks at a point of the picture; also `double-click`, `right-click` and `middle-click` |
| `jarvia screen scroll SCREEN X Y NOTCHES` | Turns the wheel at a point; a positive number scrolls down, and 30 is the most |
| `jarvia screen key KEYS` | Presses keys together, such as `ctrl+s` or `enter` |
| `jarvia screen type [--terminal] TEXT` | Writes the text where the cursor is; `--terminal` for a terminal window |
| `jarvia screen stop` | Refuses every action above from now on; this is what the stop key runs |
| `jarvia screen start` | Lets the actions through again; the helper runs it once for each new request |

- **Screens** are numbered from left to right, from 1. Two outputs that show the same area count
  as one screen.
- **A picture** is always 1280 points wide, whatever the size of the screen. A point is counted
  from the left and the top edge of the picture, and Jarvia works out the place on the desktop.
  The pictures are `screen/screen-1.png` and so on in the helper folder; each look replaces them.
- **The pointer and the keyboard** are two virtual devices that Jarvia creates for one action and
  removes again. Creating one takes about a second.
- **Text** goes through the clipboard and is pasted, so that every letter arrives as written on
  any keyboard layout. Afterwards Jarvia puts back the text that the clipboard held.

The helper does at most 30 actions for one request, never types a password, and stops when a
command fails.

## The stop key

Bind a key combination to `jarvia screen stop`, and you can stop a task at any moment. In Plasma:
System Settings, Keyboard, Shortcuts, "Add New", "Command or Script". Enter the full path of
`jarvia`, followed by `screen stop`, and give it a combination such as Meta+Escape.

After the stop, each screen command fails with "The owner stopped the screen work", and the
helper says "Stopped." An action that has begun still ends, which takes at most two seconds.
Your next request that needs the screen works again.

## What must be there

- Linux with KDE Plasma.
- `spectacle` for the pictures and `qdbus6` for the clipboard. Plasma brings both along.
- Your user may write to `/dev/uinput`. Many systems allow that for the user who sits at the
  machine. Check it with `test -w /dev/uinput && echo yes`.

## Try it

1. Run `jarvia screen look`. It prints one line for each screen. Open a file that it names: it
   shows that screen, with the pointer.
2. Open a text editor on screen 1. Run `jarvia screen look 1`, open the picture and read off a
   point in the text area, for example 640 and 360.
3. Run `jarvia screen click 1 640 360`. The pointer jumps there and the editor has the cursor.
4. Run `jarvia screen type "Grüße, yz @ €"`. The editor shows exactly this text.
5. Run `jarvia screen key ctrl+a`. The whole text is selected.
6. Run `jarvia screen scroll 1 640 360 3` over a long page. The page moves down.
7. Run `jarvia screen click 1 5000 5`. It prints one line that says the point is outside the
   picture, and clicks nothing.
8. Run `jarvia screen stop`, then `jarvia screen look`. It prints that the owner stopped the
   screen work. Run `jarvia screen start`, then `jarvia screen look` again. It works.
9. Bind the stop key as above and press it. `jarvia screen look` is refused again.
10. Start Jarvia and say "what is on my screen?". The helper answers in one or two sentences.
11. Say "open the calculator and work out 12 times 12 with the buttons". The helper opens the
    app, clicks the buttons and says the result.
12. Give it a long task on the screen and press the stop key. The pointer stops, and Jarvia says
    "Stopped."

## What it cannot do

- It works only on Linux with KDE Plasma. On macOS and on other desktops, `jarvia screen` says
  that it cannot see or use the screen there yet.
- It is slow. Each step takes some seconds, so a task of ten steps takes about a minute.
- You cannot stop it by voice yet, only with the stop key. Jarvia does not set up the key; you
  bind it once. Plain Escape cannot be the stop key, because your apps need it.
- The stop is a rule that the helper follows: after it, the helper begins again only for a new
  request. Nothing but the skill keeps it from running `jarvia screen start` itself.
- Every look sends what is on your screens to Claude, as any file that the helper reads. Keep off
  the screen what must not go there.
- The guard judges command lines. It judges a text typed with `--terminal` as a command, so
  `jarvia screen type --terminal "rm -rf ~"` is refused. A text typed into any other window, a
  key such as Enter and a click stay outside the guard: it cannot judge what they do. The rules against paying, sending and deleting by a click are rules of the
  skill, which the helper follows, and not a lock.
- It shares the pointer and the keyboard with you. If you move the mouse during a task, a click
  may land elsewhere.
- It cannot drag, and it cannot hold a key while it clicks.
- A letter key means the place of that letter on a US keyboard. On another layout, `ctrl+z` may
  press what you know as `ctrl+y`. Text typed with `jarvia screen type` is not affected.
- Typed text passes through the clipboard, so it shows in the clipboard history. A picture in the
  clipboard is lost when Jarvia types text; text is put back.
