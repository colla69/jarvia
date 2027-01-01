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

- `device` is the name of the microphone, or a part of it that fits only one microphone.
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
- **The microphone disappears:** after 5 seconds without any sound data, the ears stop with one
  error that names the microphone.
- **The microphone cannot be opened:** the error names it. Jarvia records at 16 kHz, or else at 48 kHz.
  If a device refuses both, leave `device` empty and choose the microphone as the default one of
  the system. The sound system then converts the sound.
