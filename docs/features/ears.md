# Ears

Jarvia takes sound from the microphone and cuts it into utterances, one for each thing you said.
All of this happens on your machine, and no sound leaves it.

`jarvia run` uses the ears when the voice is on, and `jarvia voice test` tries them; see
[the voice](voice.md).

## What you need

- **Linux:** the PortAudio library. On Debian and Ubuntu, install the package `libportaudio2`. On
  Arch and Manjaro, install `portaudio`.
- **macOS:** version 14 or later on Apple silicon. PortAudio comes with Jarvia. macOS asks once
  whether the terminal may use the microphone.

On first use, Jarvia fetches the Silero VAD model (2 MB, MIT license) from GitHub into `models/`
in the helper folder. Jarvia checks the checksum of the file, and git ignores the folder.
After that, the ears need no network.

## Settings

```toml
[ears]
device = ""            # empty means the system default
pause_seconds = 1.0
renew_seconds = 1.0
```

- `device` is the name of the microphone, or a part of it that fits only one microphone. The
  name that the sound settings of the system show works too, such as `"Example Buds"` for a
  Bluetooth headset. Capital letters do not matter.
- `pause_seconds` is the silence that ends an utterance, from 0.1 to 10 seconds. If Jarvia
  cuts you off while you think, make it longer.
- `renew_seconds` is how often Jarvia renews the text that it shows while you speak, from 0.1
  to 10 seconds.

When you change `[ears]` while `jarvia run` runs, Jarvia opens the microphone again with the new
settings within a few seconds, without a restart. The conversation goes on.

## Live hearing

While you speak, Jarvia turns everything you said so far into text again, every
`renew_seconds`, and the window shows that text with `…` at its end. A later pass can correct
an earlier one, because it hears more of the sentence. Jarvia hears the utterance once more
after 0.3 seconds of silence. If you stay silent, that text is your line, so nothing is heard
again when the pause ends the utterance.

The microphone button (tooltip `Mute mic`) in [the window](desk.md#the-window) makes Jarvia
drop all that the microphone hears until you press it again.

## How Jarvia cuts the sound

- An utterance starts when the model hears speech. It keeps the 0.3 seconds before that, so
  the first sound of a word is not lost.
- It ends after `pause_seconds` of silence.
- Jarvia drops an utterance with less than 0.3 seconds of speech, such as a cough.
- Jarvia cuts an utterance at 60 seconds. What you say after that starts the next one,
  which also needs 0.3 seconds of speech.

## When something is wrong

- **The microphone sends only silence:** this happens with a Bluetooth headset when the earbud
  that holds the microphone is not in your ear. After 10 seconds in which every sample is
  exactly 0, Jarvia says once, in the window and aloud: "Your microphone sends only silence. If
  it is a headset, check that the earbud with the microphone is in your ear and not muted."
  When sound arrives again, it says once: "I hear your microphone again.", or another wording
  of it. A quiet room is not
  silence, because a working microphone always sends some noise.
- **The microphone is not there:** a headset that is off, not connected or out of reach. In
  `jarvia run` the window says once that Jarvia cannot hear you and names the microphone. Jarvia
  then looks for it every 5 seconds. When it is there, the window says "I hear you again." or
  another wording of it. You
  do not restart anything and you do not change a setting.
- **The microphone disappears while Jarvia runs:** after 5 seconds without any sound data,
  Jarvia treats it as not there, as above.
- **The name fits several microphones:** the note lists them. Write more of the name.
- **A Bluetooth headset gives no microphone:** a headset offers its microphone only in its
  headset mode. Jarvia does not switch the mode of a device, so it waits until the system
  offers the microphone.
- **The microphone refuses the sample rate:** Jarvia records at 16 kHz, or else at 48 kHz.
  If a device refuses both, leave `device` empty and choose the microphone as the default one of
  the system. The sound system then converts the sound.

The log of the service gets one short line at each of these moments, so that you can see later
when the microphone was gone: `microphone_lost` with the reason when it is not there,
`microphone_back` when it is there again, `microphone_silent` after the 10 seconds of silence,
and `microphone_sound_back` at the first sound after that. The log never holds what you said.

## Try it

1. Run `jarvia voice devices` and find your microphone in the list.
2. Put its name into `device` under `[ears]`, or leave it empty for the system default.
3. Run `jarvia voice test`. The first time, Jarvia fetches the Silero VAD model. Then it speaks
   one sentence and listens.
4. Say one sentence and stop. After `pause_seconds` of silence, it prints `Heard:` and your words.
5. Run it again and only cough. It waits on, because it drops an utterance with less than 0.3
   seconds of speech.
6. Set `pause_seconds = 3`, run it again and make a short pause in the middle of the sentence.
   The pause no longer ends the utterance.
7. With a Bluetooth headset, start `jarvia run`, take out the earbud that holds the microphone
   and wait 10 seconds. Jarvia says that the microphone sends only silence. Put the earbud back
   and speak. Jarvia says that it hears your microphone again.

## What it cannot do

- It cannot bring the sound of a silent microphone back itself.
- It does not find a microphone that is muted but still sends noise.
- It cuts an utterance at 60 seconds.
- It does not hear what is shorter than 0.3 seconds of speech.
- While Jarvia speaks, it drops a sound shorter than half a second, and with
  `interrupt = "stop word"` all but the stop words; see [hearing](hearing.md#interrupting-jarvia).
- It cannot open a device that refuses both 16 kHz and 48 kHz.
