# Plan: Jarvia brings its own helper

Decided on 31 December 2026. It builds on [architecture.md](architecture.md).

## Why

Jarvia is only the voice. The thinking is done by a Claude Code session, the helper. Until
now the owner had to point Jarvia at a helper project of their own, so Jarvia worked only
on a machine that already had one. A capable assistant also has to grow: new abilities
must arrive without a change to the voice.

So Jarvia brings its own helper. On a machine it knows, it starts that machine's helper.
On a machine it has never seen, it creates one and gets to know the machine. Every
machine is treated the same way, the owner's own included. A helper project that already
exists there is one more session Jarvia can see and message. Jarvia never depends on it.

## The three pieces

| Piece | Holds | Lives in |
|---|---|---|
| Jarvia | Ears, mouth, the conversation loop, the guard | This repository |
| The abilities | What every helper needs: sessions, status, named routines, and one pack per system | This repository, as a plugin that Jarvia hands to the brain |
| The machine's helper | What is true only on that machine: hardware, audio devices, project folders, the allowed actions, local skills, a logbook | A private folder on that machine, never published |

The abilities stay apart from the machine's facts. Otherwise each machine's copy drifts
away from the others.

## Decisions

### 1. The helper folder

- It is `~/jarvia-helper`. The environment variable `JARVIA_HOME` moves it.
- It holds the settings too, in `config.toml`. The helper may read them, but only the owner
  changes them.
- It is a git repository without a remote. Each change the helper makes to its notes
  and skills has a history and can be undone, and nothing about the machine can be
  pushed anywhere.
- Jarvia creates it when it is missing, and uses it by default. The config no longer
  needs a folder.

### 2. The helper may act, and the guard stops what is dangerous

A helper that may do almost nothing is of no use. So it may do everything, except what is
hard to undo or could harm the owner. The template holds:

| File | For |
|---|---|
| `CLAUDE.md` | Who the helper is, its rules, and an empty "This machine" section that the survey fills in |
| A logbook | One dated line for each change the helper makes to the machine or to itself |
| The allowed actions, `allowed-actions.txt` | Empty at first. The owner lists actions here that run without a question. |
| The blocked actions, `blocked-actions.txt` | Empty at first. The owner lists actions here that never run on this machine. |

The guard is a hook that looks at each action before it runs. It has three answers:

| Answer | For example |
|---|---|
| The action runs | Everything that is not in the two rows below |
| The action needs a yes | Deleting files, installing packages, `sudo`, stopping a service or a session, `git push`, writing a file outside the helper folder |
| The action never runs | Reading a key or a password, wiping the home folder or a disk, piping a download into a shell, changing the files that steer the helper |

A command can have several parts, and the strictest answer counts for all of them. An
allowed action needs no yes, but it never lifts a "never".

The yes works like this:

1. The guard refuses the action, remembers it in `.jarvia/` in the helper folder, and tells
   the brain to ask.
2. The brain says in one sentence what it will do, and asks for a yes.
3. Jarvia writes down what the owner says before it hands it to the brain. The brain cannot
   write there, so it cannot say yes to itself.
4. The brain tries the same action again. The guard lets it run once, if the owner said yes
   after the question and in the last five minutes. Any other answer means no.

`.jarvia/refused.log` holds a line for each action that needed a yes or never runs. If the
guard itself fails, the action does not run.

The guard is part of Jarvia, which hands it to the brain at each start through `--settings`,
so a fix to it reaches every helper. It protects against mistakes. It is not a wall: it reads
the command, but it cannot see what a script does that the command starts.

### 3. The abilities are a plugin in this repository

Jarvia hands the plugin to the `claude` command each time it starts the brain. Nothing is
copied into the helper folder.

| Layer | Example | Updated by |
|---|---|---|
| Jarvia itself | The guard | A new Jarvia version |
| Jarvia's plugin | Open and message sessions, status report, named routines | A new Jarvia version |
| Plugins the owner installs in the helper | The owner's own standards | Their marketplace |
| The helper's own skills | A routine only this machine has | The owner |

A person who clones Jarvia gets a working assistant without any marketplace.

### 4. The first start on an unknown machine

The helper looks, read-only:

- The system, its version and the desktop
- Processor, memory and graphics card
- The audio devices and the default ones
- The tools it needs (`claude`, `git`, `gh`) and whether each is signed in
- Folders that look like projects, in the usual places
- The Claude Code sessions that are running

The helper learns whether a tool is signed in only from that tool's own status command.
It never reads a credential file, never asks a command to show a token, and writes only
"signed in" or "not signed in".

Then it asks three things it cannot know:

1. What to call the owner.
2. Which of the folders it found are project folders.
3. Which headset to use, if it found more than one.

It keeps the form of address in its notes, and tells the owner that the `address` setting in
the `[character]` section of the config sets it for good.

It writes "This machine" into its `CLAUDE.md` and makes its first logbook entry.

It changes nothing on the machine, and it reads no file contents in the projects. It
surveys again only when the owner asks: "look at this machine again". Then it updates
its notes and logs what changed.

### 5. One pack per system, with the same abilities

| Ability | Linux (KDE Plasma, PipeWire) | macOS |
|---|---|---|
| Volume, mute, switch output | `wpctl` | `osascript` |
| Open an app, list and focus windows | `gtk-launch` and the desktop's tools | `open` and `osascript` |
| Show a notification | `notify-send` | `osascript` |
| Open, list and stop sessions | `claude` | `claude` |

The same words work on both systems. The helper picks the pack from the survey. On a
desktop the pack does not cover, it says so plainly. More abilities come later, one at
a time.

### 6. The order

| Step | Builds | Proven by |
|---|---|---|
| 1 | The helper folder: created from the template when missing, a local git repository, used by default | The agents |
| 2 | The template: `CLAUDE.md`, the logbook and the allowed actions, with the guard | The agents; the owner for a real session |
| 3 | The plugin, handed to the brain, with the session abilities | The agents for the wiring; the owner for a real session |
| 4 | The first-start survey and its three questions | The agents with a fake brain; the owner for the real run |
| 5 | The Linux pack | The owner, on a Linux machine |
| 6 | The macOS pack | The owner, on a Mac |

- Each step ends in something the owner can try with `jarvia chat`.
- Each issue says what its agent could not check, and gives the owner the exact
  sentence to try.
- The voice comes after all six. Everything here works in text, and the speech engines
  still need a run on a real machine first.

## What the agents cannot prove

They have no microphone, no desktop and no real `claude` in their tests. They prove
logic. That the volume changes, or that a survey reads a real machine, needs the owner.

## Not verified

- The macOS column of the packs has not been run on a Mac. Some commands need a
  permission that macOS asks for once.
- Whether `--plugin-dir` gives a `claude -p` brain every skill of the plugin, as it does
  for an interactive session.
- Whether a real `claude` obeys the guard. The tests run the hook without it.
- Whether a real `claude` asks for the yes in one clear sentence, and then repeats the action
  unchanged. If it changes the action, the guard asks again.
- Whether speech recognition writes a spoken yes in one of the forms that the guard knows.
