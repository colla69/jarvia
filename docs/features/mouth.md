# The mouth

Jarvia speaks text aloud with [Piper](https://github.com/OHF-Voice/piper1-gpl). Piper runs on
this machine: no text and no sound leaves it.

`jarvia run` speaks through the mouth when the voice is on; see [the voice](voice.md).

## What it does

- Jarvia cleans the text first. It drops Markdown marks and emoji. A URL becomes "a link", and a
  file path becomes its last part. Code in backticks is spoken as its words.
- Jarvia cuts the text into sentences. It plays the first sentence while it makes the next.
- Jarvia can be cut off in the middle. The sound then stops at once.

## The voice

The default voice is `en_GB-alan-medium`. Its two files lie in the folder `models` inside the
helper folder (`~/jarvia-helper`, or the folder that `JARVIA_HOME` names).

On first use, Jarvia fetches the default voice, about 63 MB, from
[`rhasspy/piper-voices`](https://huggingface.co/rhasspy/piper-voices) on Hugging Face, the
place that Piper's own download fetches from. Jarvia says so in one line first. The address is
pinned to one commit, and Jarvia checks both files against their SHA-256 checksums. A file with
another checksum is not kept. The folder `models` gets a `.gitignore`, so the voice stays out
of the git history of the helper folder. You can delete the folder; Jarvia then fetches the
voice again.

Jarvia does not fetch another voice, because it has no checksum for it. When that voice is
missing, Jarvia says the command that fetches it, with the Python of Jarvia's own venv and the
full path of the folder. For the default helper folder, run from the Jarvia checkout, the
command looks like this:

```sh
.venv/bin/python -m piper_tts.download_voices de_DE-thorsten-medium --download-dir ~/jarvia-helper/models
```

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
- `device`: the name of the sound output, or a part of it that fits only one output. Empty means
  the system default. The name that the sound settings of the system show works too, such as
  `"Example Buds"` for a Bluetooth headset. When the output refuses the sample rate of the
  voice, Jarvia converts the sound to the output's own rate.

When the output with that name is not there, such as a headset that is off, Jarvia does not
speak the sentence and never plays it on another output. In `jarvia run` the window shows the
sentence and says once why Jarvia cannot speak. Jarvia looks for the output again at each
sentence, so it speaks again by itself once the headset is connected.

When you change `[mouth]` while `jarvia run` runs, Jarvia uses the new settings within a few
seconds, without a restart. A sentence that it speaks at that moment ends in the old voice.

## On Linux

The package `sounddevice` needs the PortAudio library. On Debian and Ubuntu it comes with
`sudo apt install libportaudio2`. On macOS, `sounddevice` brings its own copy.
