# Everyday abilities

The helper does small things for you when you ask: a status, the volume, an app, a notification,
a routine. Jarvia hands these abilities to Claude Code as a plugin at each start, so a new
version of Jarvia brings new abilities to every helper folder. The helper does each action
first and then confirms it in a few words, without asking for a yes.

## Everywhere

| Ability | Say, for example |
|---|---|
| Name the running sessions and message them; see [sessions](sessions.md) | "Which sessions are running?" |
| Open, list and stop a session with Remote Control in one of your projects | "Open a session in alpha." |
| Give a short status of the sessions, in three sentences at most | "What's up?" |
| Repeat the last thing that Jarvia said unasked | "What was that?" |
| Sum up what Jarvia said unasked lately | "What did I miss?" |
| Run, name or write a routine | "What routines do you know?" |
| Look at the machine again and update the notes about it | "Look at this machine again." |

"What was that?" and "What did I miss?" read `notices.log` in the helper folder; see
[notices](notices.md).

## On Linux

On Linux with PipeWire, the helper can also do these things on your desktop:

| Ability | Say, for example |
|---|---|
| Change the volume, in steps of 10 percent and up to 100 percent | "Louder." or "Volume to 40." |
| Mute and unmute the output or the microphone | "Mute." or "Mute the microphone." |
| Name the audio outputs and switch between them | "Switch to the headphones." |
| Open an app from `/usr/share/applications` | "Open the browser." |
| Show a notification | "Send me a notification that says hello." |

## On macOS

| Ability | Say, for example |
|---|---|
| Change the volume, in steps of 10 percent and up to 100 percent | "Louder." or "Volume to 40." |
| Mute and unmute the output | "Mute." |
| Name the audio outputs | "Which outputs are there?" |
| Open an app from the Applications folder | "Open the browser." |
| Bring an app to the front | "Go to the mail app." |
| Show a notification | "Send me a notification that says hello." |

The first time the helper brings an app to the front, macOS may ask you for permission. You can
change the answer later in the system settings, under "Privacy & Security", "Automation".

## Routines

A routine is a named list of steps, one file in `routines/` of the helper folder, such as
`good-morning.md`. Its first line is the name that you say, such as `Good morning`. Each line
after it is one step in plain words, such as `Tell me which sessions are running`.

- Say the name, and the helper does the steps in their order. The guard checks each step. If it
  refuses one, the helper stops and says which step and why.
- Ask "what routines do you know?", and the helper names them.
- Say "make a routine called good morning that tells me the sessions and the time", and the
  helper writes the file, notes it in `logbook.md` and reads the steps back to you.

A helper folder that existed before has no `routines/` until you ask for the first routine.

## The programs that must be installed

- **Linux:** `wpctl` of PipeWire for the sound, `gtk-launch` for the apps and `notify-send` for
  the notifications.
- **macOS:** nothing; the helper uses only commands that macOS brings along, such as `osascript`,
  `open` and `system_profiler`.

## Try it

1. Start Jarvia and say "what's up?". The helper names the running sessions in a few sentences.
2. Run `jarvia notify "Test notice."`, then say "what was that?". The helper repeats it.
3. Say "volume to 40". The volume of your output changes to 40 percent, and Jarvia says so.
4. Say "louder". The volume goes up by 10 percent.
5. Say "mute", then "unmute". The sound goes away and comes back.
6. Say "open the browser". Your browser opens.
7. Say "send me a notification that says hello". A desktop notification shows `hello`.
8. Say "make a routine called test that tells me the time". Then say "test". The helper says the
   time. `routines/` in the helper folder has the new file.
9. On Linux, say "which outputs are there?" and then "switch to" one of them. The sound moves
   there.

## What it cannot do

- It cannot list windows or pick one window of an app, on either system. On Linux, it cannot
  bring an app to the front either.
- On macOS, it cannot switch the audio output or mute the microphone.
- On Linux, it works only with PipeWire. On another desktop or sound system, the helper says that
  it cannot do this yet.
- It never sets the volume above 100 percent.
- A notification loses quotation marks, line breaks and a few special characters of your text.
- The everyday actions do not go into `logbook.md`.
