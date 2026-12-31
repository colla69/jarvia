# Ears

Jarvia takes sound from the microphone and cuts it into utterances, one for each thing you said.
All of this happens on your machine, and no sound leaves it.

This is the first part of the ears. No command uses it yet, and Jarvia does not turn the
utterances into text yet.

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
pause_seconds = 0.8
```

- `device` is the name of the microphone, or a part of it that fits only one microphone.
- `pause_seconds` is the silence that ends an utterance, from 0.1 to 10 seconds. If Jarvia
  cuts you off while you think, make it longer.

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
