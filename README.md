# Jarvia

"Just a rather very intelligent asshole."

Jarvia is a voice in front of your Claude Code sessions. You talk into a headset, Jarvia
turns your speech into text on your own machine, hands it to a Claude Code session, and
speaks the answer. It also speaks up when a job finishes or needs an answer.

**Status: early.** You can type to a Claude Code session and read its short answers. Jarvia
also prints what the session says by itself, for example when a background job finishes, what
your scripts tell it to say, and which issues on GitHub got a label that you watch.
Nothing listens or speaks yet. [docs/architecture.md](docs/architecture.md) says what is
being built.

To see what Jarvia can do, and how to try each feature, read [docs/features/](docs/features/README.md).

## Try it

You need Python 3.12 or later, git, and Claude Code 2.1.295 or later, installed and signed
in. An older Claude Code goes on with an action when the guard described below cannot start.

1. Run `scripts/setup.sh`.
2. Run `.venv/bin/jarvia chat`, type a question and press Enter. To stop, press Ctrl+D or
   Ctrl+C.

In a terminal, the chat looks like this:

```
You: which sessions are running?

Jarvia: One moment, sir.
Jarvia: There are three: alpha, beta and gamma.

You: 
```

A line that Jarvia says while you type appears above your line, and your text stays. With
piped input or output, Jarvia prints only the answers, one per line.

### Run it in the background

Run `.venv/bin/jarvia run`. Jarvia puts an icon in the system tray: a circle with the letter
J, in one colour for each state, and a tooltip that names the state. A left click opens or
hides a small text window, where you type and read as in the chat. Closing the window or
pressing Escape only hides it. When Jarvia says something while the window is hidden, you
get a desktop notification, and the icon shows that there is something unread.

The menu of the icon has `Open`, `What did I miss?`, `Open the helper folder` and `Quit`.
Only `Quit` ends Jarvia. On a desktop without a system tray, the window stays open, and
closing it or pressing Escape ends Jarvia.

Only one Jarvia runs for each user. A second `jarvia run` shows the window of the first one
and ends. `.venv/bin/jarvia show` brings the window to the front, ready for typing. Put it on
a keyboard shortcut of your desktop, with the full path to `.venv/bin/jarvia`:

- **KDE Plasma:** open System Settings, then Keyboard, then Shortcuts. Choose
  `Add New`, then `Command or Script`, enter `/path/to/jarvia show`, and set a key.
- **macOS:** in the Shortcuts app, make a shortcut with the action `Run Shell Script`
  and the text `/path/to/jarvia show`. In its details, choose `Add Keyboard Shortcut`.

On the first start, Jarvia creates its helper folder, `~/jarvia-helper`, and starts Claude
Code there. The folder is a private git repository without a remote. It also holds your
[settings](#settings).

Jarvia then gets to know the machine. It looks at the system, the hardware, the audio
devices, the tools and the folders that hold git repositories, and changes nothing. It asks
what to call you, which folders hold your projects and, if it found several headsets, which
one to use. It writes what it learned to `CLAUDE.md` and `projects.txt` in the helper folder.
If you stop before it is done, it starts again the next time.

The helper may do everything on your machine that is not dangerous. A guard looks at each
action before it runs:

| Action | What happens |
|---|---|
| Deleting files, installing packages, `sudo`, stopping a service, changing whether Jarvia starts at login, updating Jarvia, `git push`, writing a file outside the helper folder, and the like | Jarvia says what it will do and waits for your yes |
| Reading keys and passwords, wiping your home folder, piping a download into a shell, touching `install/` in the helper folder, and the like | Never runs |
| Everything else | Runs at once |

Your yes counts once, for exactly that action, and for five minutes. Say or type "yes", "go
ahead" or "do it". Any other answer means no.

You can change this for your machine with two files in the helper folder. If an action should
need no yes, add it to `allowed-actions.txt`. If an action should never run, add it to
`blocked-actions.txt`. Both files explain how to write a line. The helper can read them and
your settings in `config.toml`, but it cannot change any of the three. To see what the guard
stopped, read `.jarvia/refused.log` there.

The guard protects against mistakes. It cannot see what a script does that the helper
starts. A command that asks for a password, such as most `sudo` commands, fails, because you
cannot type the password in the chat. A `--settings` argument in your `extra_args` can switch
the guard off, so do not use one there.

If your helper folder existed before, Jarvia adds `blocked-actions.txt` and `.jarvia/` to it
and changes nothing else. Its `CLAUDE.md` may still say that the guard refuses everything
else, so take over the rules from
[the new one](src/jarvia/helper_template/CLAUDE.md).

### Start it at login

If Jarvia runs already, choose `Quit` in its menu. Then run `.venv/bin/jarvia service install`.
Jarvia starts at once, and each time you log in to the desktop. It needs no `sudo`.

| Command | What it does |
|---|---|
| `jarvia service install` | Starts Jarvia now and at each login |
| `jarvia service status` | Says whether Jarvia starts at login, and whether the service is running |
| `jarvia service uninstall` | Stops Jarvia and no longer starts it at login |

After a crash, Jarvia starts again by itself. After `Quit`, it stays off until the next login.
If you moved Jarvia or changed your `PATH` or `JARVIA_HOME`, run `jarvia service install`
again. The service keeps both variables of the terminal where you installed it. It needs the
`PATH` to find `claude` and `gh`, and `JARVIA_HOME` to find your helper folder.

- **Linux:** the command writes `~/.config/systemd/user/jarvia.service`. It works on a desktop
  that starts `graphical-session.target` of systemd. To read the log, run
  `journalctl --user -u jarvia`.
- **macOS:** the command writes `~/Library/LaunchAgents/io.github.jarvia.plist`.

### Install a copy that updates itself

Jarvia can keep an installed copy of itself, separate from the folder where you work on it. Run
`.venv/bin/jarvia update install` once. If Jarvia starts at login, it starts the installed copy
from then on. If not, run `.venv/bin/jarvia service install` afterwards.

| Command | What it does |
|---|---|
| `jarvia update install` | Installs the newest version and lets the service at login start it |
| `jarvia update now` | Gets the newest version, switches to it and restarts the service |
| `jarvia update status` | Says which version is installed, and which newer one is known |

**The installed copy follows the branch `dev`.** That is where every change arrives first, so
you get new things early, and now and then something is broken. An update downloads code from
the public repository and runs it on your machine with your rights. To follow another branch,
or your own fork, set `branch` or `repository` under `[update]` in the [settings](#settings).

**The installed copy updates itself while it runs as the service.** Every 15 minutes it builds the
newest version. When one is ready, it waits until you have said or typed nothing for a minute
and no answer is under way, but no longer than 30 minutes. Then it says "Updating myself. Back
in a moment." or another wording of it, restarts, and the new version tells you what changed. If the new version cannot be
installed or fails its self-check, Jarvia tells you once and stays on the old one. If Jarvia cannot
look, for example without a network, it stays quiet and tries again in the next round.
`jarvia chat`, a Jarvia from a working folder and an installed copy that you started by hand
never update themselves. To update only on command, set `automatic = false` under `[update]`. To
check more or less often, set `check_every_minutes`, 5 or more.

A new version must pass a self-check before Jarvia switches to it. If the new version then
starts twice without showing its tray icon or its window, the next start goes back to the
version before, and Jarvia tells you. On macOS, that next start can be your next login,
because macOS starts Jarvia again only after a crash.

The installed copy is in `install/` in the helper folder. Do not change anything there. To
remove it, run `jarvia service uninstall` first and then delete `install/`.

### What the helper can do

Jarvia hands its abilities to Claude Code as a plugin at each start, so a new version of
Jarvia brings new abilities to every helper folder.

| Ability | Say, for example |
|---|---|
| Name the running sessions and message them | "Which sessions are running?" |
| Open, list and stop a session with Remote Control in one of your projects | "Open a session in the tax project." |
| Give a short status | "What's up?" |
| Repeat what Jarvia said unasked | "What was that?" or "What did I miss?" |
| Run a routine, a named list of steps in `routines/` of the helper folder | "What routines do you know?" |
| Look at the machine again and update the notes about it | "Look at this machine again." |

A folder that existed before has no `routines/` until you ask for the first routine.

On Linux with PipeWire, the helper can also do these things on your desktop:

| Ability | Say, for example |
|---|---|
| Change the volume, up to 100 percent | "Louder." or "Volume to 40." |
| Mute and unmute the output or the microphone | "Mute." or "Mute the microphone." |
| Name the audio outputs and switch between them | "Switch to the headphones." |
| Open an app from `/usr/share/applications` | "Open the browser." |
| Show a notification | "Send me a notification that says hello." |

The helper uses `wpctl`, `gtk-launch` and `notify-send`, so these must be installed. It
cannot list windows or switch between them yet.

On macOS, the helper can do these things on your desktop:

| Ability | Say, for example |
|---|---|
| Change the volume, up to 100 percent | "Louder." or "Volume to 40." |
| Mute and unmute the output | "Mute." |
| Name the audio outputs | "Which outputs are there?" |
| Open an app from the Applications folder | "Open the browser." |
| Bring an app to the front | "Go to the mail app." |
| Show a notification | "Send me a notification that says hello." |

The helper uses only commands that macOS brings along. The first time it brings an app to the
front, macOS may ask you for permission. It cannot switch the audio output, mute the
microphone or list windows yet.

To open sessions, Jarvia needs the folders that hold your projects in `projects.txt` in the
helper folder, one per line, for example `~/code`. The first look at the machine fills it in,
and you can change it at any time. A project is a folder directly inside one of
them. Jarvia starts `claude remote-control --name <project>` in that folder, so you can
also reach the session from the Claude app. The session runs on after Jarvia ends, and asks
you before each action in the usual way. Its output goes to `sessions/<project>.log` in the
helper folder. You can also run `jarvia session open <project>`, `jarvia session list` and
`jarvia session stop <project>` yourself. Remote Control asks once whether to turn it on,
and whether you trust a folder. Answer both by running `claude remote-control` once in the
project folder yourself. If a session ends within a few seconds of its start, Jarvia tells
you the last line of its log.

### Let Jarvia tell you when work is done

A script, a hook or a scheduled job can make a running chat say something:

```
.venv/bin/jarvia notify "The backup is done."
```

The command puts the text into `notices/` in the helper folder. If no chat runs, the text
waits there for the next one. Another program can also write a file there itself: write
`name.tmp` first, then rename it to `name.txt`. Jarvia says the first 500 characters and
deletes the file.

Jarvia can also watch repositories on GitHub and say when an issue or an open pull request
gets a label. Name the repositories under `[watch]` in the settings below. Jarvia asks
through the `gh` command, so install it and sign in with `gh auth login` first. Jarvia never
reads your login. It watches the newest 1000 issues of each repository.

When the helper sends a message to another session and expects a reply, it runs
`jarvia wait start NAME`. Jarvia then shows `Waiting for NAME, 3 min` below the prompt or
above the typing line, says from time to time that it still waits, and after a while asks
whether to keep waiting. `jarvia wait end NAME` ends the wait, and `jarvia wait list` names
the open waits. Each wait is a file in `waits/` in the helper folder.

Jarvia adds everything it says unasked to `notices.log` in the helper folder. If your helper
folder existed before, add the lines `notices/`, `waits/` and `notices.log` to its
`.gitignore`.

### Settings

Your settings are in `config.toml` in the helper folder, normally
`~/jarvia-helper/config.toml`. A new helper folder gets this file with every setting
commented out. To change a setting, remove the `#` in front of it, write your value and
restart Jarvia. If your helper folder existed before, create the file yourself. Every line is
optional, and this example shows the defaults:

```toml
[brain]
command = "claude"
extra_args = []                       # more arguments for the command

[character]
name = "Jarvia"                       # what the voice calls itself
address = "sir"                       # how it addresses you

[attention]
names = ["jarvia", "jarvis", "java"]  # speech recognition mishears the name
window_seconds = 20                   # time for a follow-up without the name

[conversation]
acknowledge_after_seconds = 2.0       # silence before it says "One moment, sir."

[update]                              # where the installed copy gets new versions
repository = "https://github.com/colla69/jarvia.git"
branch = "dev"
automatic = true                      # update by itself while it runs as the service
check_every_minutes = 15              # how often to look for a new version, 5 or more

[watch]
repositories = []                     # for example ["ada/engine", "ada/loom"]
labels = ["on-dev", "needs-input"]    # Jarvia says when an issue gets one of these
every_seconds = 60                    # how often to ask GitHub, 30 or more

[waiting]                             # while Jarvia waits for the reply of another session
update_every_seconds = 120            # how often it says that it still waits, 0 for never
ask_after_seconds = 900               # when it asks whether to keep waiting, 0 for never

[sessions]                            # how the left column of the window finds your sessions
local_every_seconds = 5               # how often to look at this machine, 2 to 300, 0 for never
helper_every_minutes = 5              # how often to ask the helper, 1 to 120, 0 for never
```

To move the helper folder, set the environment variable `JARVIA_HOME` to a full path or to one
that starts with `~/`. If it names a folder that exists, Jarvia uses it and does not write its
template there. If the folder does not exist, Jarvia creates it.

Older versions read `~/.config/jarvia/config.toml` and had a setting `folder` under
`[brain]`. If you still have that file, Jarvia tells you at the start. Move it to the helper
folder yourself, and use `JARVIA_HOME` in place of `folder`.

[docs/character.md](docs/character.md) describes the character. The voice mode will use
`[attention]` when it exists; `jarvia chat` answers every line.

To use another config file, run `.venv/bin/jarvia chat --config <path>`. The guard does not
protect that file.

## Develop

You need Python 3.12 or later.

| Task | Command |
|---|---|
| Set up | `scripts/setup.sh` |
| Test | `scripts/test.sh` |
| Lint | `scripts/lint.sh` |

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).
