# Settings and the helper folder

## The helper folder

On the first start, Jarvia creates its helper folder, `~/jarvia-helper`, and starts Claude Code
there. The folder is a private git repository without a remote. It holds your settings, the notes
about your machine in `CLAUDE.md` and `projects.txt`, and what Jarvia keeps, such as `notices/`,
`waits/`, `sessions/` and `models/`. The menu of the tray icon opens it with
`Open the helper folder`.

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
and restart Jarvia. The [README](../../README.md#settings) lists the settings, and each feature
page names its own.

While `jarvia run` runs with the voice on, it picks up changes to `[ears]`, `[hearing]` and `[mouth]` within a few
seconds, without a restart. Every other change needs a restart.

The section `[sessions]` says how the left column of the window finds your sessions:

```toml
[sessions]
local_every_seconds = 5      # how often to look at this machine; 2 to 300, 0 for never
helper_every_minutes = 5     # how often to ask the helper; 1 to 120, 0 for never
```

A value outside these ranges stops the start with a message. [The board](sessions.md#the-board)
says what both do.

To use another file, start Jarvia with `--config <path>`. The guard does not protect that file.

Older versions read `~/.config/jarvia/config.toml`. If you still have that file, Jarvia tells you
at the start. Move it to the helper folder yourself.

## Changing a setting by voice

Say "call me boss from now on". Jarvia names the setting and the new value, and asks for a yes.
After the yes, it writes the value into `config.toml`. [Changing a setting by voice](setup.md)
says more, with the commands `jarvia settings list`, `get` and `set`.

## Try it

1. Run `jarvia chat` once. The folder `~/jarvia-helper` exists, with a `config.toml` in it.
2. Run `jarvia settings list`. It prints every setting with its value.
3. Run `jarvia settings set conversation.acknowledge_after_seconds 5`. The line in `config.toml`
   loses its `#` and gets the new value.
4. Run `jarvia settings set conversation.acknowledge_after_seconds -1`. It prints the reason,
   exits with 1 and leaves the file as it was.
5. Start Jarvia and say "call me boss from now on". Jarvia asks for a yes. After "yes",
   `jarvia settings get character.address` prints `boss`.
6. Run `JARVIA_HOME=/tmp/other-helper jarvia chat`. Jarvia creates that folder and uses it.
7. Change a word in the rules of `~/jarvia-helper/CLAUDE.md`, above `## This machine`, and start
   Jarvia. The word is gone, the notes under `## This machine` are still there, and
   `git -C ~/jarvia-helper log -1` shows `Refresh the rules from the template`.

## What it cannot do

- Most changes need a restart. Only `[ears]`, `[hearing]` and `[mouth]` change while
  `jarvia run` runs with the voice on.
- By voice, it cannot change `brain.command`, `brain.extra_args` or anything in `[update]`.
- A change by voice goes to the helper folder, never to a file that you named with `--config`.
- It does not move an old settings file for you.
- The helper cannot edit `config.toml`, `allowed-actions.txt` or `blocked-actions.txt` itself.
- It does not keep a change that you make above `## This machine` in `CLAUDE.md`. The next start
  replaces it with the rules of the template.
