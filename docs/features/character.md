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
rules for the helper. The address appears in the rules and in "One moment, sir.", which Jarvia
says when an answer takes longer than `acknowledge_after_seconds`:

```toml
[conversation]
acknowledge_after_seconds = 2.0
```

Neither may be empty. Say "call me boss from now on" to change the address; see
[changing a setting by voice](setup.md). Restart Jarvia afterwards.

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
   Jarvia says "One moment, sir."
3. Say "call me boss from now on", and "yes" when Jarvia asks. Restart Jarvia.
4. Ask something slow again. Jarvia now says "One moment, boss."
5. Run `jarvia settings set character.name Friday` and restart `jarvia run`. The tooltip of the
   tray icon starts with `Friday:`.

## What it cannot do

- It answers every line, even one without its name. The `[attention]` settings have no effect
  yet.
- It cannot change the name or the address while it runs. A restart is needed.
- The rules for the helper are fixed. Only the name and the address change.
