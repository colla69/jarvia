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
for `ears.device` or `mouth.device`, or the name that the sound settings of the system show.

## Jarvia's own microphone and output on Linux

On Linux, PortAudio names only a few devices, such as `pulse` and `default`, so a USB or
Bluetooth microphone is not in its list. `jarvia voice devices` therefore also lists the inputs
and outputs of the sound system, PipeWire or PulseAudio, each with `system:` in front. Put such
a name into `ears.device` or `mouth.device`:

```toml
[ears]
device = "system:alsa_input.usb-Example_Mic.mono-fallback"
```

The plain name works as well. When PortAudio does not know a name, Jarvia looks for it among
the devices of the sound system, in the name that the system shows and in the `system:` name:

```toml
[ears]
device = "Example Buds"

[mouth]
device = "Example Buds"
```

Jarvia looks the name up each time it opens the microphone or the output. A headset that
connects later is therefore found without a restart. While the name fits no device, Jarvia
waits; it never takes another device in its place. When the name fits several devices, Jarvia
names them and takes none.

Only Jarvia's own streams move. Jarvia never changes the system default, the mode of a device
or the sound of another program.

A Bluetooth headset gives good sound only while nobody uses its microphone. A microphone of
another device keeps the headset in its good mode.

## Try it

1. Run `jarvia voice test`. Jarvia speaks one sentence, and prints what you say after it and how
   long hearing took.
2. Type "turn the voice on" in the window of `jarvia run`, and "yes" when Jarvia asks. Restart
   `jarvia run`.
3. Say "what's up?". The tray shows "listening" while you speak. The window shows your line, and
   Jarvia speaks the answer.
4. Ask a question with a long answer. While Jarvia speaks, say "stop". The speech stops, and the
   rest of the answer appears in the window only.
5. Type a line in the window. Jarvia answers it as well, and speaks the answer.
6. Set `device` under `[ears]` to a made-up name, such as `"no such microphone"`. Within a few
   seconds, the window names the problem with the microphone, and typing still works. Set it back.
7. Say "turn the voice off", say yes, and restart. Jarvia is silent again.

## What it cannot do

- It answers everything that it hears, even without its name. It has no wake word yet.
- While it speaks, it hears only "stop" or "quiet", said on its own.
- It cannot be interrupted with other words.
- It does not use the call button of the headset.
- It does not know who speaks.
- Turning the voice on or off needs a restart.
