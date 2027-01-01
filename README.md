# Jarvia

"Just a rather very intelligent asshole."

Jarvia is a voice in front of your Claude Code sessions. You talk into a headset, and it
answers in a sentence or two. It speaks up when a job finishes or a session needs you.

```text
You:    Jarvia, which sessions are running?
Jarvia: Two, sir: alpha and beta.
You:    Tell alpha to run the tests.
Jarvia: Sent. I will tell you when it answers.
Jarvia: alpha is done. The tests pass.
```

## What it can do

- Talk and listen on your machine: [the voice](docs/features/voice.md)
- Open, message and watch your sessions: [sessions](docs/features/sessions.md)
- Say when something happened: [notices](docs/features/notices.md)
- Sit in the tray with a small window: [the desk](docs/features/desk.md)
- Read, answer and send your mail: [mail](docs/features/mail.md)
- Read your books aloud: [books](docs/features/books.md)
- Change the volume, open apps and run routines: [everyday abilities](docs/features/everyday.md)
- Update itself: [the update](docs/features/update.md)

The rest, with how to try each part, is in [what Jarvia can do](docs/features/README.md).

## What stays on your machine

No audio leaves your machine. Speech to text and text to speech run locally. Jarvia opens no
network port. It starts the unmodified `claude` command and never reads your Claude login.

The helper does what you ask without asking for a yes. A guard refuses only a short never-list,
such as wiping a folder or reading a token; [the guard](docs/features/guard.md) has the list.

## Start

You need:

- Linux or macOS
- Python 3.12 or later, and git
- Claude Code 2.1.295 or later, installed and signed in; an older one can pass an action
  when [the guard](docs/features/guard.md) cannot start

Then:

1. Run `scripts/setup.sh`.
2. Run `.venv/bin/jarvia run`. A J appears in the tray. Click it to open the window.
3. The first start gets to know your machine and asks you a few questions. Answer them in
   the window.
4. Type "turn the voice on", then restart `jarvia run`. Jarvia now hears you through the
   headset.
5. Say "Jarvia, what's up?"

More ways to run it:

- Start it each time you log in: [start at login](docs/features/service.md)
- Keep a copy that updates itself: [the update](docs/features/update.md)
- Type to it in a terminal with `jarvia chat`: [the desk](docs/features/desk.md)

## Status

Jarvia is one person's tool, in daily use on Linux and macOS. The installed copy follows the
branch `dev`, where every change arrives first, so now and then something is broken.

## Develop

| Task | Command |
|---|---|
| Set up | `scripts/setup.sh` |
| Test | `scripts/test.sh` |
| Lint | `scripts/lint.sh` |

The design and the plans are in [docs/](docs/README.md).

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).
