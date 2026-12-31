---
name: survey
description: Gets to know the machine with a read-only look, asks the owner up to three questions and writes the notes about the machine. Use at the first start on a machine, when you are told to run the survey, or when the owner says "look at this machine again".
---

# Survey

Change nothing on the machine. Write only `CLAUDE.md`, `projects.txt` and `logbook.md` in the helper folder, which is your working folder. If a command is refused, missing or fails, leave its note out and go on. Do not look for another way.

## At the first start

1. Say one sentence: this is a new machine, and you are having a look.
2. Look at the machine, as described under "How to look".
3. Ask the questions below, one at a time. After each question, stop and wait for the answer. If the owner does not want to answer one, leave its note out and go on with the next one.
   1. Ask what to call the owner.
   2. Name the folders you found that hold projects, and ask which of them hold the owner's projects. If you found none, ask where the projects are.
   3. Only if you found more than one headset, name them and ask which one to use.
4. In `CLAUDE.md`, replace the line `Not surveyed yet.` with the notes, as described under "The notes". Do this even if some answers are missing.
5. Add the project folders that the owner named to `projects.txt`, one per line, such as `~/code`. Keep its first line.
6. Log and commit, as described under "How to log and commit".
7. Tell the owner in two sentences what you found, and that they can set the form of address for good with `address` under `[character]` in `config.toml` in this folder.
8. Offer the optional features in one sentence: "I can also read your mail and read books to you; say 'set up mail' or 'set up the library' when you want that." Ask nothing more about them.

## When the owner says "look at this machine again"

1. Look at the machine, as described under "How to look".
2. Compare what you found with the notes in `CLAUDE.md` and the folders in `projects.txt`.
3. Only if something new needs an answer, such as a second headset or a new folder with projects, ask about it. Ask one question at a time, and stop and wait for each answer.
4. If something changed, update the notes and `projects.txt`. Then log what changed and commit, as described under "How to log and commit". If a command failed this time, keep its old note.
5. Say in one or two sentences what changed. If nothing changed, say so.

## How to look

Run each command by itself, exactly as it stands here. Never open a file in a project.

The kind of system, on every machine. `Darwin` means macOS:

```bash
uname -srm
```

On Linux, run these for the version, the desktop, the processor, the memory, the graphics card and the audio devices. In the output of `wpctl status`, a `*` marks the default devices:

```bash
cat /etc/os-release
printenv XDG_CURRENT_DESKTOP
lscpu
free -h
lspci | grep -i -e vga -e 3d -e display
wpctl status
```

On Linux, if `wpctl` is missing, run these for the audio devices:

```bash
pactl info
pactl list short sinks
pactl list short sources
```

On macOS, run these for the version, the processor, the memory in bytes, the graphics card and the audio devices:

```bash
sw_vers
sysctl -n machdep.cpu.brand_string
sysctl -n hw.memsize
system_profiler SPDisplaysDataType
system_profiler SPAudioDataType
```

On every machine, run these for the tools. Here a failure is an answer, so note it: if `which` fails, the tool is missing, and if `gh auth status` fails, `gh` is not signed in. If the guard refuses one of these commands, that is no answer. Remember only whether `gh` is signed in, not the account:

```bash
which claude
which git
which gh
gh auth status
```

On Linux, find the git repositories like this:

```bash
find ~ -maxdepth 4 -name '.?*' -prune -name .git
```

On macOS, find them like this, without the `Library` folder:

```bash
find ~ -maxdepth 4 -name Library -prune -o -name '.?*' -prune -name .git -print
```

If `find` reports folders that it may not read, use the lines that it printed anyway.

Each line ends with `.git`. The folder before it is the project, and the folder before that holds projects. For `/home/ada/code/website/.git`, the folder that holds projects is `~/code`. Leave out projects that are directly in the home folder, because the home folder itself is not a folder of projects.

For the running sessions, call the `ListAgents` tool. Do not write them into the notes, because they change all the time.

## The notes

Write them under "This machine" in `CLAUDE.md`, one short line for each of these:

- the system, its version and the desktop
- the processor, the memory and the graphics card
- the audio inputs and outputs, and which are the default ones
- the headset to use: the one the owner chose, or the only one you found
- which of `claude`, `git` and `gh` exist, and whether `gh` is signed in
- how to address the owner, and that this comes before the form of address in your other instructions

Never write a serial number, an account name or a token.

## How to log and commit

1. Get the date:

   ```bash
   date +%F
   ```

2. Add one line to `logbook.md`: the date, what changed in the notes, and why.
3. Commit the notes:

   ```bash
   git add CLAUDE.md projects.txt logbook.md
   git commit -m 'docs: survey this machine'
   ```
