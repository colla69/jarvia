# Hearing

Jarvia turns what you say into text with [whisper.cpp](https://github.com/ggml-org/whisper.cpp).
This runs on your machine, and no sound leaves it. The microphone is not connected yet, so
`jarvia run` does not use this part so far.

## Setting it up

In `config.toml` of the helper folder:

```toml
[hearing]
model = "small"
language = "en"        # or "de", "it", "auto"
hints = ["Jarvia"]
```

| Setting | What it does |
|---|---|
| `model` | The whisper model, such as `base`, `small`, `medium` or `large-v3-turbo`. A bigger one hears better and is slower. A name that ends in `.en` knows only English |
| `language` | The language you speak. With `auto`, whisper detects it for each utterance, and a short one can be taken for the wrong language |
| `hints` | Names and rare words that whisper should expect, so that it spells them right |

## The model

Jarvia fetches the model from Hugging Face the first time it needs it, and says before that how
big it is. `small` is about 490 MB. The file goes into `models/` in the helper folder, which git
ignores. You can delete the folder; Jarvia then fetches the model again.

## An old processor

**Whisper does not start.** The ready-made `pywhispercpp` package for Linux (seen with 1.5.3) needs
a processor with AVX2. Without AVX2, the system ends the whole process with "illegal instruction"
when the model loads. So Jarvia looks for `avx2` in `/proc/cpuinfo` before it fetches or loads a
model, and stops with a clear error if it is missing.

In that case, build the package on this machine. You need a C++ compiler and CMake. Run this with
the `python` that runs Jarvia; the error shows its full path:

```sh
python -m pip install --force-reinstall --no-deps --no-binary pywhispercpp pywhispercpp
```

To use a graphics card, put `GGML_VULKAN=1` before the command. If you built the package before
without it, add `--no-cache-dir`, or `pip` takes the old build again. Jarvia accepts a package that
was built on the machine, with or without AVX2.

`jarvia update` installs each new version into a new environment, with the ready-made package again.
To make `pip` always build this package, add this to `~/.config/pip/pip.conf`:

```ini
[install]
no-binary = pywhispercpp
```

**Whisper is slow.** On an old processor without a graphics card, `small` needed minutes for seven
seconds of sound. Choose a smaller model there, such as `base`. Jarvia logs at the level INFO how
long each transcription took, without the words. Loading the model is not part of that time. Python
shows these lines only where logging is set to INFO, and `jarvia run` does not do that yet.

## What is left out

On silence or noise, whisper invents text. Jarvia drops these:

- text that is only in brackets or parentheses, such as `[BLANK_AUDIO]` or `(wind blowing)`
- music notes, and words between them
- a lone "you" or "Thank you." when the sound is two seconds long or shorter. The shortest
  utterance from the microphone is already about 1.4 seconds, with the sound before the
  speech and the pause after it.

The list is the table in `src/jarvia/voice/heard_text.py`.
