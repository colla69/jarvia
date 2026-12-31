# The mouth

Jarvia speaks text aloud with [Piper](https://github.com/OHF-Voice/piper1-gpl). Piper runs on
this machine: no text and no sound leaves it.

The mouth is not yet connected to `jarvia run`. That comes in a later change.

## What it does

- Jarvia cleans the text first. It drops Markdown marks and emoji. A URL becomes "a link", and a
  file path becomes its last part. Code in backticks is spoken as its words.
- Jarvia cuts the text into sentences. It plays the first sentence while it makes the next.
- Jarvia can be cut off in the middle. The sound then stops at once.

## The voice

The default voice is `en_GB-alan-medium`. Its two files lie in the folder `models` inside the
helper folder (`~/jarvia-helper`, or the folder that `JARVIA_HOME` names).

Jarvia does not fetch the voice yet. When the voice is missing, Jarvia says the command that
fetches it, with the Python of Jarvia's own venv and the full path of the folder. For the
default helper folder, run from the Jarvia checkout, the command looks like this:

```sh
.venv/bin/python -m piper_tts.download_voices en_GB-alan-medium --download-dir ~/jarvia-helper/models
```

Before it says the command, Jarvia creates the folder `models` with a `.gitignore`, so the
voice, about 60 MB, stays out of the git history of the helper folder.

## Settings

```toml
[mouth]
voice = "en_GB-alan-medium"
speed = 1.15
device = ""            # empty means the system default
```

- `voice`: the name of a Piper voice. Jarvia refuses a path.
- `speed`: 1.0 is the voice's own speed. A higher number is faster. The default 1.15 is a
  little faster.
- `device`: the name of the sound output. Empty means the system default. When the output refuses
  the sample rate of the voice, Jarvia converts the sound to the output's own rate.

## On Linux

The package `sounddevice` needs the PortAudio library. On Debian and Ubuntu it comes with
`sudo apt install libportaudio2`. On macOS, `sounddevice` brings its own copy.
