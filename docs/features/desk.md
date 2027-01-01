# The desk

`jarvia run` keeps Jarvia in the background, with an icon in the system tray and a small text
window. You type and read there as in `jarvia chat`. With [the voice](voice.md) on, you also
talk to it.

## The tray icon

The icon is a circle with the letter J. Its colour shows the state, and its tooltip names it:

| Colour | State |
|---|---|
| Blue | waiting for you |
| Yellow | thinking |
| Green | answering |
| Teal | listening |
| Purple | said something while the window was hidden |
| Red | the brain could not be started or died |

A left click opens or hides the window. The menu has `Open`, `What did I miss?`,
`Open the helper folder` and `Quit`. `What did I miss?` opens the window and asks that question.
Only `Quit` ends Jarvia. An answer that is under way gets 10 seconds to end.

## The window

Closing the window or pressing Escape only hides it. When Jarvia says something while the window
is hidden, you get a desktop notification. A longer text is cut to 199 characters and `…`, and the icon turns
purple.

On a desktop without a system tray, the window stays open, and closing it or pressing Escape ends
Jarvia. The window says so.

## One Jarvia per user

Only one Jarvia runs for each user. A second `jarvia run` shows the window of the first one,
prints `Jarvia is already running.` and ends. `jarvia show` brings the window to the front, ready
for typing. Put it on a keyboard shortcut of your desktop; the [README](../../README.md) says how
on KDE Plasma and on macOS.

The two find each other through a local socket of the system, not through a network port. Two
users on one machine each have their own Jarvia.

## Try it

1. Run `jarvia run`. The blue J appears in the tray.
2. Click the icon with the left button. The window opens. Type "what's up?" and press Enter. The
   icon turns yellow while Jarvia thinks, and the answer appears in the window.
3. Press Escape. The window hides, and Jarvia keeps running.
4. Run `jarvia notify "Test notice."` in a terminal. A desktop notification shows the text, and
   the icon turns purple.
5. Run `jarvia run` a second time. It prints `Jarvia is already running.`, and the window of the
   first one opens.
6. Hide the window and run `jarvia show`. The window comes to the front.
7. Choose `Quit` in the menu of the icon. The icon goes away, and `jarvia show` now prints
   `Jarvia is not running. Start it with: jarvia run`.

## What it cannot do

- Without a system tray, it has no icon and no notifications, and the window cannot hide.
- A notification shows at most 200 characters.
- `jarvia show` cannot start Jarvia. It only brings a running one to the front.
- It cannot run twice for the same user, not even with another `--config`.
- If an answer takes longer than 10 seconds after `Quit`, a `claude` process can be left
  behind.
