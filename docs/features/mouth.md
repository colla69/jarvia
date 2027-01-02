# The mouth

Jarvia speaks text aloud with [Piper](https://github.com/OHF-Voice/piper1-gpl). Piper runs on
this machine: no text and no sound leaves it.

`jarvia run` speaks through the mouth when the voice is on; see [the voice](voice.md).

## What it does

- Jarvia cleans the text first. It drops Markdown marks and emoji. A URL becomes "a link", and a
  file path becomes its last part. Code in backticks is spoken as its words. The `#` before a
  number goes, so `issue #229` is spoken as "issue 229". Other numbers stay as digits, and
  Piper reads them aloud; the window and the threads always show the digits.
- Jarvia cuts the text into sentences. It plays the first sentence while it makes the next.
- During an answer, Jarvia reads the helper's text as it arrives, and starts to make the sound
  of each sentence as soon as the sentence is complete, while an earlier one is still heard. At
  most 3 sentences are made ahead. The sentences are still said in order, and the window shows a
  sentence only when its turn comes. So from the second sentence on, you hear no pause for
  Piper, as long as the helper has already written the sentence.
- Only a sentence that starts from silence, such as the first of an answer, is cut into
  clauses. Jarvia cuts such a sentence of more than 30 characters after a comma, a semicolon or
  a colon, and makes the sound of one clause at a time. Piper gives the sound only when the
  whole text is ready, so a shorter piece is heard sooner. A clause of fewer than 12 characters
  stays with its neighbour, and a comma in a number such as `1,000` cuts nothing. A sentence
  that is made while another one is heard goes to Piper in one piece, which sounds more natural.
- When the output is missing, such as a headset that is off, Jarvia makes no sound at all: it
  looks up the output before Piper starts.
- Jarvia keeps the sound output open for 20 seconds after it spoke. The sentences of one answer
  then follow each other, and a Bluetooth headset stays awake that long instead of waking up for
  each sentence. Jarvia still looks up the output before each sentence; when the output is gone,
  Jarvia closes the open one at once.
- When the first sound of a text comes more than one second after Jarvia got the text, the log
  gets a line `synthesis_slow`, with the seconds and the number of characters, never the text.
  When the sound output takes more than one second to play the start of a sound, the log gets a
  line `output_slow`, with the seconds. When more than 0.3 seconds of silence pass between the
  end of one sentence and the first sound of the next, the log gets a line `gap_slow`, with the
  seconds. The silence of a mood does not count, and neither does a wait for the helper: the
  line comes only when the next sentence was there at once.
- When Jarvia is cut off, muted, or gets new sound settings, it forgets the sentences it made
  ahead.
- Jarvia can be cut off in the middle. The sound then stops at once. By default you just
  speak over it: half a second of your speech stops it, and what you said reaches the helper.
  With a loudspeaker, set `interrupt = "stop word"` under `[hearing]`, and say "stop" or
  "quiet" instead. See [interrupting Jarvia](hearing.md#interrupting-jarvia).
- While you speak, Jarvia waits with the next answer or notice until you have finished, at
  most 10 seconds. The text shows in the window at once.
- The speaker button (tooltip `Mute voice`) in [the window](desk.md#the-window) keeps Jarvia
  silent until you press it again; the answers still show.

## Moods

The voice follows the mood of a sentence, so that bad news sounds like bad news. The helper
starts a sentence with a mark: `[grave]` for bad news or a failure, `[light]` for a dry remark,
`[urgent]` for something that cannot wait. Most sentences get no mark and sound as before.
Jarvia removes the mark before the window, `jarvia chat`, the threads or the mouth get the
sentence, so you never see or hear it. A Markdown link such as `[light](https://example.org)`
is no mark. The apology for a failed answer is grave. A notice that the helper marked is said in
its moods too.

| Mood | Speed | Liveliness | Variation of length | Volume | Silence after the sentence |
|---|---|---|---|---|---|
| plain | 1.0 | 1.0 | 1.0 | 1.0 | 0 s |
| light | 1.08 | 1.4 | 1.8 | 1.0 | 0.1 s |
| grave | 0.82 | 0.8 | 0.8 | 0.85 | 0.4 s |
| urgent | 1.15 | 1.0 | 0.7 | 1.0 | 0 s |

Each value multiplies the value of a plain sentence: the speed multiplies `speed` under
`[mouth]`, and the liveliness and the variation multiply the voice's own `noise_scale` and
`noise_w_scale`. The silence comes after the last sound of the sentence, never before its first
sound, and a stop ends it too. Nobody has listened to these values yet. `jarvia voice moods`
speaks one made-up sentence in each mood, and prints the name of the mood first. It does not use
the microphone.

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
moods = true
parallel_chunks = 1
```

- `voice`: the name of a Piper voice. Jarvia refuses a path.
- `speed`: 1.0 is the voice's own speed. A higher number is faster. The default 1.15 is a
  little faster.
- `device`: the name of the sound output, or a part of it that fits only one output. Empty means
  the system default. The name that the sound settings of the system show works too, such as
  `"Example Buds"` for a Bluetooth headset. When the output refuses the sample rate of the
  voice, Jarvia converts the sound to the output's own rate.
- `moods`: `true` or `false`. With `false`, every sentence sounds plain. The marks are still
  removed.
- `parallel_chunks`: a whole number from 1 to 4. It says how many chunks of speech Piper makes
  at the same time. A chunk is a sentence, or a clause of the first sentence. The processor
  cores are divided between the chunks, and the chunks still play in their order. With the
  default 1, Piper makes one chunk after the other, as before.

### Choosing `parallel_chunks`

One chunk already uses several cores, so more chunks at once are not always faster. Run
`jarvia voice speed` to see it on your machine. It makes a made-up answer of three sentences
with 1, 2 and 3 chunks at a time and plays nothing. For each number it prints the seconds until
the first chunk is ready, the seconds until all chunks are ready, and the seconds of speech
that came out. The first time counts most, because it is the silence before Jarvia speaks. Put
the number with the shortest times into `parallel_chunks`. When the times are about the same,
keep 1.

When the output with that name is not there, such as a headset that is off, Jarvia does not
speak the sentence and never plays it on another output. In `jarvia run` the window shows the
sentence and says why Jarvia cannot speak. While Jarvia still cannot speak, the window says it
again at a sentence a minute or more later, because another note may have replaced it. Jarvia
looks for the output again at each sentence, so it speaks again by itself once the headset is
connected. The window then says "I can speak again." or another wording of it.

The log of the service gets one short line for each problem: `mouth_failed` with the details
at the first sentence that cannot be spoken, `mouth_failed_again` and the reason at each later
one, and `mouth_back` at the first sentence that is spoken again. The log never holds the
words of a sentence.

When you change `[mouth]` while `jarvia run` runs, Jarvia uses the new settings within a few
seconds, without a restart. A sentence that it speaks at that moment ends in the old voice.

## On Linux

The package `sounddevice` needs the PortAudio library. On Debian and Ubuntu it comes with
`sudo apt install libportaudio2`. On macOS, `sounddevice` brings its own copy.

## Try it

1. Run `jarvia voice test`. The first time, Jarvia says in one line that it fetches the voice,
   about 63 MB. Then it speaks a sentence.
2. Turn [the voice](voice.md) on, start `jarvia run`, and in a terminal run
   `jarvia notify "See https://example.com and /tmp/made-up/notes.txt."`. Jarvia says "a link"
   for the address and only `notes.txt` of the path.
3. With a headset, ask a question with a long answer. While Jarvia speaks, speak a sentence over
   it. The sound stops within about half a second, the rest of the answer only shows, and your
   sentence reaches the helper. With `interrupt = "stop word"` under `[hearing]`, say "stop"
   instead: the sound stops at once.
4. Set `speed = 1.5` under `[mouth]` while `jarvia run` runs. Within a few seconds, the next
   answer is faster.
5. Set `voice = "de_DE-thorsten-medium"` and run `jarvia voice test`. It prints the command that
   fetches that voice, and speaks nothing.
6. Run `jarvia voice devices`, put an output name into `device` under `[mouth]`, and ask
   something. The answer comes out of that output.
7. With a Bluetooth headset as the output, ask for an answer of three sentences. The sentences
   follow each other without a pause for the headset to wake up. Ask a second question within
   20 seconds: its answer starts without that pause too.
8. Ask for an answer with one long sentence full of commas. The first words come sooner than
   before. Look in the log for `synthesis_slow` or `output_slow` lines.
9. With `device` set to your headset, switch the headset off and ask something. The window shows
   the answer and the note that Jarvia cannot speak. Switch the headset on and ask again. Jarvia
   speaks the answer, and the window says "I can speak again." or another wording of it.
10. Run `jarvia voice moods`. Jarvia prints `plain:`, `light:`, `grave:` and `urgent:`, and
    speaks the same sentence after each. The grave one is slower and quieter, and a pause
    follows it. Then ask something that fails, such as the state of a made-up build: a bad
    answer sounds grave, and neither the window nor the voice shows a mark. Set `moods = false`
    under `[mouth]` and run `jarvia voice moods` again: the four sentences sound the same.
11. With `jarvia run`, ask about an issue by its number. The window shows `issue 229` in digits,
    and the voice says the number correctly. Then run
    `jarvia notify "Issue #229 is at 68 % since 11:58, on version 2.4.0, with 1,000 lines."`.
    Jarvia does not say the `#`, and each number sounds right.
12. With `jarvia run` and the voice on, ask for an answer of three sentences. The second and the
    third follow the first without a wait. Look in the log: no `gap_slow` line comes for them.
    Speak over Jarvia during the second sentence: it stops at once, and the third is not heard.
13. Run `jarvia voice speed`. Nothing plays. It prints three lines, for 1, 2 and 3 chunks at a
    time, and a last line that names `mouth.parallel_chunks`. Set `parallel_chunks` under
    `[mouth]` to the fastest number, start `jarvia run`, and ask for an answer of three
    sentences. The sentences come in their order, and speaking over Jarvia still stops it at
    once.

## What it cannot do

- It fetches only the default voice. Another voice you fetch with the command that it names.
- It takes no path as a voice, only a Piper voice name.
- A sentence that it speaks when the settings change ends in the old voice.
- `jarvia chat` does not speak. Only `jarvia run` with the voice on does.
- A long first sentence without a comma, a semicolon or a colon is still made in one piece, so
  its first word waits until Piper has made all of it.
- A sentence that the helper has not written yet cannot be made ahead. Its wait is the helper's.
- The 20 seconds, the clause lengths and the 3 sentences ahead have no setting.
- `jarvia voice speed` measures only the default text and the plain mood, and it does not
  choose the number for you. Piper does not run on the graphics card.
- A chunk that Piper is making when you stop Jarvia is still made to its end, but it never
  plays.
- The melody of the voice does not change with the mood, only its pace, liveliness, volume and
  pauses. The values of the moods have no setting each.
- A headset that falls asleep after the 20 seconds wakes up again for the next answer.
- Stopping Jarvia by speech needs a headset. Through a loudspeaker the microphone hears
  Jarvia's own voice, and Jarvia stops itself; use `interrupt = "stop word"` there.
