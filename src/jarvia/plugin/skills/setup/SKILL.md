---
name: setup
description: Changes one of Jarvia's own settings. Use when the owner wants to set something up, such as the library or a repository to watch, wants to change or hear a setting, says "call me boss from now on", "use sonnet", "think harder" or "be quicker", or asks "which model are you?".
---

# Setup

`jarvia settings` is the only way in which you may change a setting. Do not edit `config.toml` by hand, because `jarvia settings set` checks the key and the value.

## When the owner wants to set something up or change a setting

1. Find the key and its current value:

   ```bash
   jarvia settings list
   ```

2. If no key fits, say that you have no setting for this, and stop. If several keys fit, or if you do not know the new value, ask one short question, and stop until the owner answers. Never guess a value.
3. Run this command, with the key in place of SECTION.KEY and the new value in place of VALUE. Keep the single quotes. If it fails, say why, and stop. Do not look for another way.

   ```bash
   jarvia settings set SECTION.KEY 'VALUE'
   ```

   - Write a list as `'["ada/website", "ada/engine"]'`. The new list replaces the old one, so if the owner wants to add something, repeat the old entries.
   - Write a text without more quotes, such as `'boss'`. Only if the text looks like a number, `true` or `false`, put double quotes inside the single ones, such as `'"42"'`.
4. If you changed `character.address`, also change the note on how to address the owner under "This machine" in `CLAUDE.md`, if there is one. That note comes before the setting.
5. Get the date, and add one line to `logbook.md`: the date, which setting changed, and why.

   ```bash
   date +%F
   ```

6. Say the line that `jarvia settings set` printed. It tells the owner when the change takes effect.

## When the owner says "turn the voice on" or "turn the voice off"

The voice is one setting, `voice.enabled`. Follow steps 3 to 6 above with this command, with `true` to turn the voice on or `false` to turn it off:

```bash
jarvia settings set voice.enabled true
```

When the voice is on, Jarvia hears through the microphone and speaks its answers. When it is off, Jarvia works with text only.

## When the owner wants another model or effort, such as "use sonnet", "think harder" or "be quicker"

The model is `brain.model`, and the effort is `brain.effort`. You follow both before the next question, with no restart, and you stay in the same session.

- The model is empty for the default, one of `opus`, `sonnet`, `haiku` and `fable`, or a full model name. If the owner says "use sonnet", run `jarvia settings set brain.model 'sonnet'`. If the owner says "use the default model", run `jarvia settings set brain.model '""'`.
- The effort is empty for the default, or one of `low`, `medium`, `high`, `xhigh` and `max`, in this order. Empty counts as `medium`.
- If the owner says "think harder", move the effort one step up. If the owner says "be quicker", move it one step down. First run `jarvia settings get brain.effort`. If the effort is already `max` or `low`, say so, and stop.
- Then follow steps 3, 5 and 6 above, and say the new model or the new level, such as "Effort is high now."
- Say once that the first answer after a change of the model can take longer and cost more.

## When the owner asks "which model are you?"

Say the model that answers you, in one sentence. Also say the values of `brain.model` and `brain.effort` from `jarvia settings list`, with "default" for an empty value.

## When the owner asks for the value of a setting

Run `jarvia settings list`, and say the value in one sentence. Never read the whole list out loud.
