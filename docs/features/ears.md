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

## How Jarvia cuts the sound

- An utterance starts when the model hears speech. It keeps the 0.3 seconds before that, so
  the first sound of a word is not lost.
- It ends after `pause_seconds` of silence.
- Jarvia drops an utterance with less than 0.3 seconds of speech, such as a cough.
- Jarvia cuts an utterance at 60 seconds. What you say after that starts the next one,
  which also needs 0.3 seconds of speech.

## When something is wrong

- **The microphone is muted:** Jarvia hears silence and waits.
- **The microphone is not there:** a headset that is off, not connected or out of reach. In
  `jarvia run` the window says once that Jarvia cannot hear you and names the microphone. Jarvia
  then looks for it every 5 seconds. When it is there, the window says "I hear you again." You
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
