# Settings and the helper folder

## The helper folder

On the first start, Jarvia creates its helper folder, `~/jarvia-helper`, and starts Claude Code
there. The folder is a private git repository without a remote. It holds your settings, the notes
about your machine in `CLAUDE.md` and `projects.txt`, and what Jarvia keeps, such as `notices/`,
`waits/`, `sessions/` and `models/`. The menu of the tray icon opens it with
`Open the helper folder`.

## The first start

On the first start in a new helper folder, the helper gets to know the machine. It looks at the
system, the hardware, the audio devices, the tools and the folders that hold git repositories,
and changes nothing. It asks what to call you, which folders hold your projects and, if it found
several headsets, which one to use. It writes what it learned to `CLAUDE.md` and `projects.txt`
in the helper folder. If you stop before it is done, it starts again the next time. Later, say
"look at this machine again" to repeat the look.

## Moving the folder

To move the folder, set the environment variable `JARVIA_HOME` to a full path or to one that
starts with `~/`. If it names a folder that exists, Jarvia uses it and does not write its template
there. If the folder does not exist, Jarvia creates it.

Jarvia owns the rules at the top of `CLAUDE.md`, everything above the line `## This machine`.
When a new version of Jarvia changes these rules, Jarvia replaces them at the next start and
commits the change. What stands under `## This machine` stays as it is. A rule of your own for the
helper goes there, or into a skill.

## `config.toml`

Your settings are in `config.toml` in the helper folder. A new helper folder gets this file with
every setting commented out. To change a setting, remove the `#` in front of it, write your value
and restart Jarvia. If your helper folder existed before, create the file yourself. Every setting
is optional. This example shows every section with its defaults, and each feature page says what
its own section does:

```toml
[brain]
command = "claude"                    # the command that starts Claude Code
extra_args = []                       # more arguments for it, such as ["--add-dir", "~/notes"]
model = ""                            # "opus", "sonnet", "haiku", "fable" or a full name; empty: default
effort = ""                           # "low", "medium", "high", "xhigh" or "max"; empty: default

[attention]
names = ["jarvia", "jarvis", "java"]  # the names it listens to, with those that get misheard
window_seconds = 20.0                 # time for a follow-up without the name

[character]
name = "Jarvia"                       # what the voice calls itself
address = "sir"                       # how it addresses you

[conversation]
acknowledge_after_seconds = 2.0       # silence before it says "One moment, sir."

[ears]
device = ""                           # the microphone, or a part of its name; empty: the default
pause_seconds = 1.0                   # silence that ends what you said
renew_seconds = 1.0                   # how often it shows what it heard so far

[hearing]
model = "small"                       # the whisper model; a bigger one hears better, slower
language = "en"                       # "en", "de", "it", or "auto"
hints = ["Jarvia"]                    # names and rare words that you say
interrupt = "speech"                  # "speech" (needs a headset) or "stop word" (loudspeaker)

[library]
folder = ""                           # the folder with your books, such as "~/Books"

[mail]
accounts = {}                         # add one by voice, or with `jarvia mail add`

[mouth]
voice = "en_GB-alan-medium"           # the Piper voice, in "models" of the helper folder
speed = 1.15                          # 1.0 is the voice's own speed
device = ""                           # the sound output; empty: the default

[router]
enabled = true                        # a small model sorts your lines while connected
model = "haiku"                       # the model that `claude --model` gets
timeout_seconds = 3.0                 # 0.5 to 30; after that, the line goes to the session

[sessions]
local_every_seconds = 5               # looks at this machine; 2 to 300, 0 for never
helper_every_minutes = 5              # asks the helper; 1 to 120, 0 for never

[tidy]
enabled = true                        # a model tidies the threads in the background
model = "sonnet"                      # the model that `claude --model` gets
every_minutes = 15                    # 1 to 1440; a pass runs only when the threads changed
timeout_seconds = 120                 # 10 to 600; after that, the pass changes nothing

[update]                              # where the installed copy gets new versions
repository = "https://github.com/colla69/jarvia.git"
branch = "dev"
automatic = true                      # update by itself while it runs as the service
check_every_minutes = 15              # 5 or more

[voice]
enabled = false                       # true: `jarvia run` hears and speaks through the headset

[waiting]                             # while Jarvia waits for the reply of another session
update_every_seconds = 120            # how often it says that it still waits, 0 for never
ask_after_seconds = 900               # when it asks whether to keep waiting, 0 for never

[watch]
repositories = []                     # GitHub repositories, such as ["ada/engine"]
labels = ["on-dev", "needs-input"]    # Jarvia says when an issue gets one of these
every_seconds = 60                    # how often to ask GitHub, 30 or more
```

The pages for the sections: [character](character.md) for `[attention]` and `[character]`,
[ears](ears.md), [hearing](hearing.md), [books](books.md) for `[library]`, [mail](mail.md),
[the mouth](mouth.md), [the connection](connection.md) for `[router]`,
[sessions](sessions.md) for `[sessions]` and `[waiting]`, [threads](threads.md#tidying) for
`[tidy]`, [the update](update.md),
[the voice](voice.md) and [notices](notices.md) for `[watch]`.

While `jarvia run` runs with the voice on, it picks up changes to `[ears]`, `[hearing]` and `[mouth]` within a few
seconds, without a restart. `jarvia run` and `jarvia chat` pick up `brain.model` and
`brain.effort` before the next question, in the same session. The first answer after a change of
the model can take longer and cost more. If the new model does not start, the helper stays with
the last one that worked and says so in one sentence. Every other change needs a restart.

The section `[sessions]` says how the left column of the window finds your sessions. A value
outside its ranges stops the start with a message. [The board](sessions.md#the-board) says what
both do.

To use another file, start Jarvia with `--config <path>`, as in `jarvia chat --config <path>` or
`jarvia run --config <path>`.

Older versions read `~/.config/jarvia/config.toml` and had a setting `folder` under `[brain]`. If
you still have that file, Jarvia tells you at the start. Move it to the helper folder yourself,
and use `JARVIA_HOME` in place of `folder`.

## Changing a setting by voice

Say "call me boss from now on". Jarvia writes the new value into `config.toml` and names the
setting. [Changing a setting by voice](setup.md)
says more, with the commands `jarvia settings list`, `get` and `set`.

## Try it

1. Run `jarvia chat` once. The folder `~/jarvia-helper` exists, with a `config.toml` in it.
2. Run `jarvia settings list`. It prints every setting with its value.
3. Run `jarvia settings set conversation.acknowledge_after_seconds 5`. The line in `config.toml`
   loses its `#` and gets the new value.
4. Run `jarvia settings set conversation.acknowledge_after_seconds -1`. It prints the reason,
   exits with 1 and leaves the file as it was.
5. Start Jarvia and say "call me boss from now on". Without a question,
   `jarvia settings get character.address` then prints `boss`.
6. Run `JARVIA_HOME=/tmp/other-helper jarvia chat`. Jarvia creates that folder and uses it.
7. Change a word in the rules of `~/jarvia-helper/CLAUDE.md`, above `## This machine`, and start
   Jarvia. The word is gone, the notes under `## This machine` are still there, and
   `git -C ~/jarvia-helper log -1` shows `Refresh the rules from the template`.
8. Start `jarvia chat`, and run `jarvia settings set brain.effort low` in another terminal. It
   prints `It takes effect before the next question.` Ask something: no restart, and the same
   session.
9. Run `jarvia settings set brain.model 'made up'` and `jarvia settings set brain.effort huge`.
   Both print the reason, exit with 1 and leave the file as it was.

## What it cannot do

- Most changes need a restart. Only `[ears]`, `[hearing]` and `[mouth]` change while
  `jarvia run` runs with the voice on, and `brain.model` and `brain.effort` while `run` or `chat`
  runs.
- By voice, it cannot change `brain.command`, `brain.extra_args` or anything in `[update]`. The
  model and the effort are in `brain.model` and `brain.effort`, which the voice can change.
- A change by voice goes to the helper folder, never to a file that you named with `--config`.
- It does not move an old settings file for you.
- The guard does not protect `config.toml`. The helper could edit it by hand. It cannot change
  `blocked-actions.txt`.
- It does not keep a change that you make above `## This machine` in `CLAUDE.md`. The next start
  replaces it with the rules of the template.
