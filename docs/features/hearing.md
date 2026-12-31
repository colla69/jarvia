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

## What is left out

On silence or noise, whisper invents text. Jarvia drops these:

- text that is only in brackets or parentheses, such as `[BLANK_AUDIO]` or `(wind blowing)`
- music notes, and words between them
- a lone "you" or "Thank you." when the sound is one second long or shorter

The list is the table in `src/jarvia/voice/heard_text.py`.
