# The character

Jarvia answers short, calm, formal and dry, and it addresses you as "sir". The helper gets these
rules at each start. [docs/character.md](../character.md) gives the reasons.

## The name and the address

```toml
[character]
name = "Jarvia"    # what the voice calls itself
address = "sir"    # how it addresses you
```

The name appears in the chat, in the window and the tooltip of [the desk](desk.md), and in the
rules for the helper. The address appears in the rules and in "One moment, sir." or another
wording of it, which Jarvia says when an answer takes longer than `acknowledge_after_seconds`:

```toml
[conversation]
acknowledge_after_seconds = 2.0
```

Neither may be empty. Say "call me boss from now on" to change the address; see
[changing a setting by voice](setup.md). Restart Jarvia afterwards.

## Varied lines

Jarvia's standard lines come in a few wordings each, so they do not sound like a machine. Jarvia
picks one at random each time, and never the same wording twice in a row. These lines vary:

- the acknowledgement of a slow answer, such as "One moment, sir." or "Give me a second, sir."
- the line after each start, such as "I am back." or "Back again."
- the apology when no answer came, such as "Something went wrong. I could not get an answer."
- "Updating myself. Back in a moment." before an update
- "I hear you again." and "I hear your microphone again." when the microphone is back
- "I use the new sound settings." after a change of the sound settings

Lines that tell you what to do, and lines that carry an error text, stay the same every time.

## Answering only when addressed

Jarvia has the code that hears whether a line was meant for it: its name at the start or the end,
with "hey" or "okay" in front, and for `window_seconds` after its own answer also without the
name. Speech recognition mishears the name, so several spellings count:

```toml
[attention]
names = ["jarvia", "jarvis", "java"]
window_seconds = 20
```

This is not switched on yet. `jarvia chat` and `jarvia run`, with or without the voice, answer
every line.

## Try it

1. Start `jarvia chat` and ask "what's up?". The answer is one to three sentences, with no list
   and no greeting.
2. Ask something that takes a while, such as "look at this machine again". After two seconds,
   Jarvia says "One moment, sir." or another wording of it.
3. Ask something slow a second time. Jarvia says a different wording than the first time.
4. Say "call me boss from now on". Jarvia changes the setting without a question. Restart Jarvia.
5. Ask something slow again. Jarvia now ends the line with "boss", as in "One moment, boss."
6. Restart `jarvia run` a few times. The line after each start, such as "I am back.", changes
   from one start to another. It can repeat, because each start begins with no memory of the
   last pick.
7. Run `jarvia settings set character.name Friday` and restart `jarvia run`. The tooltip of the
   tray icon starts with `Friday:`.

## What it cannot do

- It answers every line, even one without its name. The `[attention]` settings have no effect
  yet.
- It cannot change the name or the address while it runs. A restart is needed.
- The rules for the helper are fixed. Only the name and the address change.
- No setting chooses the wordings. They are fixed in the code.
- Some lines never vary: the lines that tell you what to do, such as the silent microphone,
  the lines with an error text, "The end." of a book, the waiting lines and the `Updated:`
  notice.
- Jarvia remembers the last pick only while it runs. After a restart, a line can repeat the
  wording from before the restart. So the line after a start can come twice in a row.
- The helper's answers do not change. Only Jarvia's own lines vary.
