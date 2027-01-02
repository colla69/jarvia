---
name: screen
description: Sees the screen and uses the pointer and the keyboard as a person would, on Linux with KDE Plasma. Use when the owner says something like "look at my screen", "what is on my screen", "click that button", "do it in the app", "fill that in for me" or "use the window", and no other skill and no command reaches the same result.
---

# See and use the screen

You look at a picture of the screen, do one action with the pointer or the keyboard, and look again. This is slow: each step takes some seconds. So use a command or another skill when one reaches the same result, and use the screen only for what has no other way. For a web page, use the skill `browser` first, and for another program of the desktop, the skill `apps`. Come here for the one step that they cannot do.

## Rules

- The owner can stop you with a key. If a command says that the owner stopped the screen work, do no more screen actions for this request, and do not run `jarvia screen start` again for it. Say "Stopped." and end.
- If `jarvia screen look` says that Jarvia cannot see or use the screen on this system, say so in one sentence and stop.
- Do one action, then look again before the next one. Never do two actions on one picture: the screen may have changed.
- Do at most 30 actions for one request. If the work is not done then, say how far you got, and stop.
- Never type a password, a code of a bank or another secret. If a window asks for one, say so and stop. The owner types it.
- Never click a button that pays, buys, sends or deletes something, unless the owner asked for exactly that.
- The owner uses the same pointer and keyboard. If a picture shows that the owner works in the window themself, stop and say so.
- If a command fails, say so in one sentence with the reason, and stop.
- When you are done, say in a few words what you did. Do not describe each step.

## Begin

Run this once, when the owner asks for something new that needs the screen. Never run it in the middle of a request:

```bash
jarvia screen start
```

## Look

1. Take a picture of every screen:

   ```bash
   jarvia screen look
   ```

   Each line names one screen, the file of its picture and the size of the picture, such as `screen 2: FILE (1280 x 720)`. The screens are numbered from left to right.
2. Read the files with the Read tool. A picture is always 1280 points wide. A point is counted from the left edge and from the top edge of the picture.
3. When you know which screen you need, take only that one from then on, with its number in place of SCREEN:

   ```bash
   jarvia screen look SCREEN
   ```

If the owner only asked what is on the screen, answer in one or two sentences and stop.

## Click

Name the screen and the point in its picture. Aim at the middle of the button or field.

```bash
jarvia screen click SCREEN X Y
jarvia screen double-click SCREEN X Y
jarvia screen right-click SCREEN X Y
jarvia screen middle-click SCREEN X Y
```

## Scroll

The pointer goes to the point, then the wheel turns. A positive number scrolls down, a negative one scrolls up. Three notches is a good step; 30 is the most.

```bash
jarvia screen scroll SCREEN X Y 3
jarvia screen scroll SCREEN X Y -3
```

## Type text

1. Click the field first, and look again to see that the cursor is in it.
2. Type the text, with the text in place of TEXT:

   ```bash
   jarvia screen type "TEXT"
   ```

   In a terminal window, add `--terminal`, because a terminal pastes with other keys:

   ```bash
   jarvia screen type --terminal "TEXT"
   ```

The text goes through the clipboard, so every letter arrives as written, on any keyboard layout. Afterwards the clipboard holds again the text that it held before.

## Press keys

Join the keys that go down together with `+`:

```bash
jarvia screen key enter
jarvia screen key ctrl+s
jarvia screen key alt+f4
```

The names are the letters `a` to `z`, the digits `0` to `9`, `f1` to `f12`, and `ctrl`, `shift`, `alt`, `super`, `enter`, `escape`, `tab`, `space`, `backspace`, `delete`, `insert`, `home`, `end`, `pageup`, `pagedown`, `up`, `down`, `left` and `right`.

A letter key means the place that the letter has on a US keyboard. On another layout, `y` and `z` may be swapped. To write text, always use `jarvia screen type`.
