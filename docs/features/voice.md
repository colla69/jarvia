# The voice

With the voice on, you talk to `jarvia run` through a headset. Jarvia hears you through the
microphone, turns what you said into text on this machine, and speaks its answer. No sound
leaves the machine.

The voice joins three parts: [the ears](ears.md) cut the sound into utterances,
[hearing](hearing.md) turns each utterance into text, and [the mouth](mouth.md) speaks.

## Turning it on

The voice is off at first. Tell Jarvia "turn the voice on", and say yes when it asks. Or run:

```sh
jarvia settings set voice.enabled true
```

Restart `jarvia run` afterwards. "Turn the voice off" sets it back to `false`.

```toml
[voice]
enabled = false
```

## What changes with the voice on

- The text window stays. It shows what Jarvia heard as your line, and what it said. You can
  still type.
- The tray shows "listening" while you speak.
- While Jarvia speaks, it does not listen. Only "stop" or "quiet", said on its own, cuts the
  speech off. The rest of that answer then appears in the window only.
- When a part does not work at start, for example when the microphone is missing, Jarvia says
  so in the window in one sentence and goes on with text only.

With the voice off, nothing changes, and Jarvia loads none of the voice packages.

## Trying it

`jarvia voice test` speaks one sentence, listens for one utterance, and prints what it heard
and how long hearing took. The time runs from the end of your utterance to the text.

`jarvia voice devices` lists the sound inputs and outputs by name. Use a name from this list
for `ears.device` or `mouth.device`.

## Not built yet

Interrupting Jarvia with other words, the headset's call button, a wake word and speaker
recognition.
