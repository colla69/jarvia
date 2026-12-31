---
name: desktop-linux
description: Changes the volume, mutes, switches the audio output, opens apps and shows notifications on a Linux desktop with PipeWire. Use on Linux when the owner says something like "louder", "quieter", "volume to 40", "mute", "unmute", "mute the microphone", "which outputs are there", "switch to the headphones", "open the browser" or "send me a notification", or wants to list or switch windows.
---

# Everyday abilities on Linux

Use this skill only when the notes under "This machine" in `CLAUDE.md` say that the system is Linux with PipeWire. If the notes say Linux but do not name the sound system, run `wpctl status` once: if it lists the audio devices, the system has PipeWire.

In every other case, say plainly that you cannot do that on this system yet, and stop.

## Rules

- Do the action first, then confirm it in a few words, such as "Louder." Do not ask before you change the volume, mute, switch the output, show a notification or open an app.
- If a name fits several apps or devices, name them and ask which one the owner means. Then stop and wait for the answer.
- If a command fails or is refused, say so in one sentence with the reason. Never try another way to reach the same result.
- Run each command by itself. Replace only the words in capitals, such as NAME, and the numbers of the volume.
- Do not write these everyday actions into `logbook.md`. They are an exception to the logbook rule in `CLAUDE.md`.

## Volume

A step is 10 percent, unless the owner names a number. Never set the volume above 100 percent, and never leave out `--limit 1.0`. If the owner asks for more than 100 percent, set 100 percent and say that this is the most you set.

Louder:

```bash
wpctl set-volume @DEFAULT_AUDIO_SINK@ 10%+ --limit 1.0
```

Quieter:

```bash
wpctl set-volume @DEFAULT_AUDIO_SINK@ 10%- --limit 1.0
```

A set level, here 40 percent:

```bash
wpctl set-volume @DEFAULT_AUDIO_SINK@ 40% --limit 1.0
```

If the owner asks how loud it is, run this. `0.40` means 40 percent:

```bash
wpctl get-volume @DEFAULT_AUDIO_SINK@
```

## Mute and unmute

"Mute" without another word means the output, not the microphone.

Mute the output, unmute it, or change it to the other state:

```bash
wpctl set-mute @DEFAULT_AUDIO_SINK@ 1
wpctl set-mute @DEFAULT_AUDIO_SINK@ 0
wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle
```

Mute the microphone, unmute it, or change it to the other state:

```bash
wpctl set-mute @DEFAULT_AUDIO_SOURCE@ 1
wpctl set-mute @DEFAULT_AUDIO_SOURCE@ 0
wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle
```

## Audio outputs

1. List the devices:

   ```bash
   wpctl status
   ```

   The outputs stand under "Audio", in the part "Sinks". Each has a number, and a `*` marks the default one.
2. If the owner asked which outputs exist, name them and say which one is in use. Leave out the numbers. Then stop.
3. If the owner wants to switch, find the output that fits what the owner said. If none fits, say which outputs exist, and stop.
4. Switch to it, with its number in place of ID. The numbers can change, so always take the number from the list that you just read:

   ```bash
   wpctl set-default ID
   ```

## Open an app

1. Find the name of the app's desktop file:

   ```bash
   ls /usr/share/applications
   ```

   If the owner named a kind of app and not its name, search for the kind instead. This finds the browsers:

   ```bash
   grep -r -l "^Categories=.*WebBrowser" /usr/share/applications
   ```

   Leave out results that are plainly not such an app, such as a bookmark editor.
2. If no file fits, say that you did not find the app, and stop.
3. Open the app, with the file name without `.desktop` in place of NAME:

   ```bash
   gtk-launch NAME
   ```

## Show a notification

Put the owner's text in place of TEXT:

```bash
notify-send "Jarvia" "TEXT"
```

The guard refuses some characters. Leave out quotation marks, line breaks and the characters `;`, `<`, `>`, `|`, `$`, `\` and the backtick, and write "and" for `&`. An apostrophe is fine.

## Windows

You cannot list windows or switch between them yet. If the owner asks for it, say so in one sentence.
