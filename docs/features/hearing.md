# Hearing

Jarvia turns what you say into text with [whisper.cpp](https://github.com/ggml-org/whisper.cpp).
This runs on your machine, and no sound leaves it. `jarvia run` uses this part when the voice is
on; see [the voice](voice.md).

## Setting it up

In `config.toml` of the helper folder:

```toml
[hearing]
model = "small"
language = "en"        # or "de", "it", "auto"
hints = ["Jarvia"]
interrupt = "speech"   # or "stop word"
```

| Setting | What it does |
|---|---|
| `model` | The whisper model, such as `base`, `small`, `medium` or `large-v3-turbo`. A bigger one hears better and is slower. A name that ends in `.en` knows only English |
| `language` | The language you speak. With `auto`, whisper detects it for each utterance, and a short one can be taken for the wrong language |
| `hints` | Names and rare words that whisper should expect, so that it spells them right |
| `interrupt` | How you stop Jarvia while it speaks: `"speech"` (the default) or `"stop word"`; see below |

When you change `[hearing]` while `jarvia run` runs, Jarvia uses the new settings within a few
seconds, without a restart. A new model is fetched first, if it is not there yet.

## Interrupting Jarvia

With `interrupt = "speech"`, you interrupt Jarvia as you would a person: you speak. Once you have
spoken for half a second without a break, Jarvia stops at once. The rest of that answer shows
in the window but is not spoken. What you said goes on as an ordinary line, whatever its words
are, so "stop" and "quiet" are ordinary lines too. A cough or a click is shorter than half a
second and stops nothing; a short sound while Jarvia speaks is dropped.

Jarvia also does not start to speak into your sentence. When an answer or a notice comes while
you speak, Jarvia shows it at once and speaks it when your utterance has ended, or after 10
seconds at most.

With a loudspeaker, the microphone hears Jarvia's own voice, which would stop it at once. Set
`interrupt = "stop word"` then. What the microphone hears while Jarvia speaks is dropped, and
only "stop" or "quiet" alone stop it. Jarvia does not wait for the end of your sentence.

The mute button for the microphone still drops all that it hears, and speech then stops
nothing.

## The model

Jarvia fetches the model from Hugging Face the first time it needs it, and says before that how
big it is. `small` is about 490 MB. The file goes into `models/` in the helper folder, which git
ignores. You can delete the folder; Jarvia then fetches the model again.

## An old processor

**Whisper does not start.** The ready-made `pywhispercpp` package for Linux (seen with 1.5.3) needs
a processor with AVX2. Without AVX2, the system ends the whole process with "illegal instruction"
when the model loads. So Jarvia looks for `avx2` in `/proc/cpuinfo` before it fetches or loads a
model, and stops with a clear error if it is missing.

In that case, run `jarvia engine build` once on this machine. It needs a C++ compiler and CMake,
builds the package into `wheels/` in the helper folder, and installs it. Each later update installs
the same package into its new environment, so you build it only once. A built package keeps its
libraries beside it, and Jarvia loads them itself. The build uses one core,
because an old processor gets too hot on more; `--cores N` lets it use more. On Linux, the build
keeps to the first N cores. `--graphics-card` builds for a graphics card through Vulkan, which
needs the Vulkan and SPIR-V headers, for example the packages `vulkan-headers` and `spirv-headers`.
`jarvia engine status` tells whether a built package is kept and which one is installed.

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

## What happened to a line

With `jarvia run`, Jarvia writes each utterance it heard into `.jarvia/heard.log` in the helper
folder: the time, what happened to it, and the text.

```
2030-05-01T09:25:20 dropped-jarvia-spoke  And then tell me the second thing.
2030-05-01T09:25:37 passed-on             Where is the answer to my question?
```

| Outcome | What happened |
|---|---|
| `passed-on` | The line went to the helper |
| `dropped-muted` | The microphone was muted during the line |
| `dropped-jarvia-spoke` | Jarvia spoke during the line, and the line did not stop it |
| `dropped-empty` | Whisper found no text, or only text that is left out, see above |
| `stopped-jarvia` | With `interrupt = "stop word"`, the line stopped Jarvia's voice |

The file holds text only, never sound, and it never leaves the machine. Git ignores the
`.jarvia` folder. Above 1 MB, Jarvia keeps only the newer half of the file. When the file cannot
be written, Jarvia goes on hearing.

## Try it

1. Set `model = "base"` under `[hearing]`, and run `jarvia voice test`. Jarvia says how big the
   model is and fetches it.
2. Say "Jarvia, what time is it?". It prints `Heard:` with the text, and how many seconds hearing
   took.
3. Set `language = "de"`, run it again and speak German. The text is German.
4. Add a rare name to `hints`, and say it. It is spelled as in `hints`.
5. Run `jarvia engine status`. It says whether a built package is kept and which one is
   installed.
6. With a headset and `jarvia run`, ask for a long answer, and speak a whole sentence over it.
   Jarvia stops within about half a second, and your sentence reaches the helper. Cough once
   while Jarvia speaks: it goes on.
7. Start a longer sentence and keep speaking while a notice comes, for example from
   `jarvia notify "A test notice."` in a terminal. Jarvia speaks the notice after your sentence.
8. With `jarvia run`, mute the microphone and say a line. Open `.jarvia/heard.log` in the helper
   folder: the line is there as `dropped-muted`.

## What it cannot do

- The ready-made package does not start on a processor without AVX2; run `jarvia engine build`.
- On an old processor without a graphics card, a big model needs minutes for a sentence.
- With `language = "auto"`, a short utterance can get the wrong language.
- It still invents text on noise that its list does not catch.
- A model name that ends in `.en` knows only English.
- `interrupt = "speech"` needs a headset. With a loudspeaker, Jarvia hears its own voice and
  stops itself; use `"stop word"` there.
- The half second and the 10 seconds have no setting.
- `heard.log` is written only by `jarvia run`, not by `jarvia voice test`. It keeps the words of
  a talk with somebody else that the muted microphone heard.
