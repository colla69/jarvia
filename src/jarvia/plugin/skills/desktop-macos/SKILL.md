---
name: desktop-macos
description: Changes the volume, mutes, names the audio outputs, opens apps, brings an app to the front and shows notifications on macOS. Use on macOS when the owner says something like "louder", "quieter", "volume to 40", "mute", "unmute", "mute the microphone", "which outputs are there", "switch to the headphones", "open the browser", "go to the mail app" or "send me a notification", or wants to list or switch windows.
---

# Everyday abilities on macOS

Use this skill only when the notes under "This machine" in `CLAUDE.md` say that the system is macOS. Otherwise, say plainly that you cannot do that on this system yet, and stop.

## Rules

- Do the action first, then confirm it in a few words, such as "Louder." Do not ask before you change the volume, mute, show a notification or open an app.
- If a name fits several apps or devices, name them and ask which one the owner means. Then stop and wait for the answer.
- If a command fails or is refused, say so in one sentence with the reason. Never try another way to reach the same result.
- If the reason is that `osascript` is not allowed to control an app, say that macOS needs the owner's permission for it. macOS asks for it once, and the owner can change the answer in the system settings, under "Privacy & Security", "Automation".
- Run each command by itself. Replace only the words in capitals, such as NAME, and the number of the volume. Keep the quotation marks as they stand here.
- Do not write these everyday actions into `logbook.md`. They are an exception to the logbook rule in `CLAUDE.md`.

## Volume

The volume goes from 0 to 100 percent. A step is 10 percent, unless the owner names a number. Never set the volume above 100 percent. If the owner asks for more, set 100 percent and say that this is the most you set.

For a set level, here 40 percent, run only this:

```bash
osascript -e "set volume output volume 40"
```

For louder or quieter:

1. Read the level:

   ```bash
   osascript -e "output volume of (get volume settings)"
   ```

   If the answer is not a number, say that macOS cannot change the volume of this output, and stop.
2. Add the step to the level, or take it away. If the result is above 100, use 100. If it is below 0, use 0.
3. Set the result with the command for a set level.

If the owner asks how loud it is, read the level and say it.

## Mute and unmute

"Mute" without another word means the output, not the microphone.

Mute the output:

```bash
osascript -e "set volume output muted true"
```

Unmute the output:

```bash
osascript -e "set volume output muted false"
```

You cannot mute or unmute the microphone on macOS yet. If the owner asks for it, say so in one sentence.

## Audio outputs

If the owner asks which outputs exist, list the devices:

```bash
system_profiler SPAudioDataType
```

The outputs are the devices with a line "Output Channels". The one in use has the line "Default Output Device: Yes". Name the outputs and say which one is in use.

You cannot switch the output on macOS yet, because macOS has no built-in command for it. If the owner asks for it, say so in one sentence.

## Open an app

1. Find the name of the app:

   ```bash
   ls /Applications /System/Applications /System/Applications/Utilities
   ```

   Safari is on every Mac, even if this list does not show it. If the owner named a kind of app and not its name, such as "the browser", look for all apps of that kind.
2. If no app fits, say that you did not find the app, and stop.
3. Open the app, with its name without `.app` in place of NAME:

   ```bash
   open -a "NAME"
   ```

## Show a notification

Put the owner's text in place of TEXT:

```bash
osascript -e 'display notification "TEXT" with title "Jarvia"'
```

Some characters break the command or are refused. Leave out quotation marks, line breaks and the characters `;`, `<`, `>`, `|`, `$`, `\` and the backtick, and write "and" for `&`. Write each apostrophe as `’`, never as `'`.

If the owner says that no notification appeared, say that macOS may be hiding it, and that the owner can check this in the system settings, under "Notifications". The notification may stand there under "Script Editor".

## Windows

If the owner wants to switch to an app, find its name as described under "Open an app". If the name has an apostrophe, use the command `open -a` from there. For every other name, bring the app to the front like this:

```bash
osascript -e 'tell application "NAME" to activate'
```

You cannot list windows or pick one window of an app yet. If the owner asks for it, say so in one sentence.
