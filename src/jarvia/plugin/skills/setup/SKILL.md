---
name: setup
description: Changes one of Jarvia's own settings after a yes. Use when the owner wants to set something up, such as the library or a repository to watch, wants to change or hear a setting, or says "call me boss from now on".
---

# Setup

`jarvia settings` is the only way in which you may change a setting. Never edit `config.toml` yourself.

## When the owner wants to set something up or change a setting

1. Find the key and its current value:

   ```bash
   jarvia settings list
   ```

2. If no key fits, say that you have no setting for this, and stop. If several keys fit, or if you do not know the new value, ask one short question, and stop until the owner answers. Never guess a value.
3. Run this command, with the key in place of SECTION.KEY and the new value in place of VALUE. Keep the single quotes. Do not ask first, because the guard stops the command the first time and tells you to ask:

   ```bash
   jarvia settings set SECTION.KEY 'VALUE'
   ```

   - Write a list as `'["ada/website", "ada/engine"]'`. The new list replaces the old one, so if the owner wants to add something, repeat the old entries.
   - Write a text without more quotes, such as `'boss'`. Only if the text looks like a number, `true` or `false`, put double quotes inside the single ones, such as `'"42"'`.
4. When the guard asks for a yes, say the key and the new value, and ask the owner to say yes. Stop here until the owner answers. Anything but a yes means no.
5. After the yes, run the same command again, unchanged. If it fails, say why, and stop. Do not look for another way.
6. If you changed `character.address`, also change the note on how to address the owner under "This machine" in `CLAUDE.md`, if there is one. That note comes before the setting.
7. Get the date, and add one line to `logbook.md`: the date, which setting changed, and why.

   ```bash
   date +%F
   ```

8. Say the line that `jarvia settings set` printed. It tells the owner that a restart is needed.

## When the owner says "turn the voice on" or "turn the voice off"

The voice is one setting, `voice.enabled`. Follow steps 3 to 8 above with this command, with `true` to turn the voice on or `false` to turn it off:

```bash
jarvia settings set voice.enabled true
```

When the voice is on, Jarvia hears through the microphone and speaks its answers. When it is off, Jarvia works with text only.

## When the owner asks for the value of a setting

Run `jarvia settings list`, and say the value in one sentence. Never read the whole list out loud.
