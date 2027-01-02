# Architecture

Decided on 30 December 2026. It replaces the phone-based design in
[brief.md](brief.md), which stays as the record of where the project started.

## The idea

Jarvia is only the voice. A Claude Code session does the thinking: the helper, which
Jarvia creates on each machine and starts itself.

```
headset  -->  ears  -->  helper session  -->  mouth  -->  headset
                              |
                    the other Claude Code sessions
```

| Part | Job | Where it lives |
|---|---|---|
| Ears | Record the microphone, notice when the owner stops talking, turn speech into text | This repository |
| Mouth | Speak a short answer; the full text stays on screen | This repository |
| Bridge | Start the normal `claude` command, send it text, read its answer | This repository |
| Helper session | Pick the project, open and message sessions, word the answer | A private helper folder that Jarvia creates on each machine. It also holds the settings. See [plan.md](plan.md) |

## Decisions

[plan.md](plan.md) holds the later decisions about the helper: where it lives, what a new one
contains, and how Jarvia gets to know a machine.

- **One Jarvia per machine.** It runs on Linux and on macOS from the same code. It
  needs no network, no login of its own and no phone.
- **All speech is local.** No audio leaves the machine.
- **A conversation, not push-to-talk.** The owner mutes with the hardware mute on the
  headset, so Jarvia needs no mute logic of its own. A muted microphone is silence.
- **The helper session is the brain.** It is a real Claude Code session, so it has
  Claude Code's own list of sessions, including those on other machines over Remote
  Control, and its own tool to message them. Jarvia keeps no project list; `projects.txt` in
  the helper folder names only the folders that hold projects.
- **The unmodified `claude` command.** Jarvia never handles a Claude login. The owner
  signs in to Claude Code as usual.
- **Jarvia speaks up.** It runs beside the sessions, so it can say that a job finished.
- **Text first, in the background.** `jarvia run` sits in the tray with a small text
  window, decided on 31 December 2026. With `[voice] enabled = true` it also hears
  through the microphone and speaks its answers; the window stays, shows what Jarvia heard
  and said, and still takes typed lines. Half a second of the owner's speech cuts Jarvia's
  speech off, and the line goes on; while the owner speaks, Jarvia waits to speak. With
  `hearing.interrupt = "stop word"`, for a loudspeaker, Jarvia ignores the microphone while it
  speaks, except for "stop" or "quiet" alone. When a voice part fails at
  start, Jarvia says so in the window and goes on with text only. With the voice off, no
  voice package is imported. The conversation runs in a worker thread, and the microphone
  in another; only the Qt main thread touches Qt objects.
- **An installed copy that can go back.** `jarvia update` keeps finished versions side by side
  in `install/versions/` of the helper folder, one per commit, each with its own `venv`. The
  link `current` names the one that runs, so a switch is one rename, and a failed build
  changes nothing. `launcher.sh` belongs to no version: it goes back to `previous` when a
  version started twice without writing its `healthy` marker. Jarvia fetches from the public
  repository without a login, and GitHub never reaches into the machine.

## Stack

| Job | Choice |
|---|---|
| Language | Python 3.12 or later |
| Tray icon and text window | Qt, through `PySide6-Essentials` |
| Microphone and playback | `sounddevice` |
| End of speech | Silero VAD |
| Speech to text | whisper.cpp |
| Text to speech | Piper |
| Tests | `pytest`, with recorded audio files and fakes; no test needs a microphone |
| Lint and format | `ruff` |

Each speech part sits behind a small interface, so an engine can be swapped without a
change to the rest. None of the engines has been run on the owner's machines yet.

## Open

- **Text in and out of the helper session.** Whether a `claude` process that Jarvia
  starts gets the same session list and messaging tools as an interactive session.
  This is the first thing to test.
- **Spoken-style answers.** One to three sentences.
- **Speed.** How long each step takes on a real machine.
- **Mute from the headset's call button.** Later.
- **Speaking over Jarvia through a loudspeaker.** With a headset, any speech cuts Jarvia off.
  Through a loudspeaker only "stop" and "quiet" do, because Jarvia would hear itself; echo
  cancelling, a wake word and speaker recognition are not built.
