# The guard

The helper does what you ask, without asking for a yes. A guard looks at each action before it
runs. Claude Code starts it as a hook before each tool call of the helper. The guard has two
answers: the action runs, or it never runs. Only a short list never runs:

| Never runs | Example |
|---|---|
| Wiping a whole folder | `rm -rf ~`, `rm -rf /etc`, `rm -rf *` |
| `rm -r` with a variable or a substitution in its target | `rm -rf $DIR`, `rm -rf "$HOME/$name"`, `rm -rf $(cat list)` |
| Destroying a disk or a file for good | `dd of=/dev/...`, `mkfs`, `shred` |
| Freezing the machine | a fork bomb |
| Running a download as a program | `curl ... \| sh` |
| Reading or changing a login or a token | `~/.ssh`, `.env`, `env`, `gh auth token`, `keyring`, `secret-tool`, `security find-generic-password` |
| Changing the guard's own files | anything under `install/`, `blocked-actions.txt`, and `.claude/settings.json` and `.claude/settings.local.json` of the helper |
| What your `blocked-actions.txt` lists | your own lines |
| A command that the guard cannot read | an open quote, `$'...'`, a here-document without its end |

Everything else runs at once: `sudo`, package managers, `systemctl`, `git push`, `gh`, `docker`,
writing a file outside the helper folder, and Jarvia's own commands, such as
`jarvia settings set`, `jarvia mail send` and `jarvia session stop`. `rm` of one file with a
variable, such as `rm "$file"`, also runs.

When the guard refuses, the helper tells you in one sentence what it wanted to do and why. It does
not look for another way. If the guard itself fails, the action does not run.

## What the helper may read

The helper may read everything under `install/`, the installed Jarvia with the code that runs
under `install/current`, and also `blocked-actions.txt` and its hook settings. It reads them with
its tools for reading, or with a command that only reads, such as `cat`, `grep`, `ls`, `find`
without `-delete` or `-exec`, or `git log`, `git show`, `git diff` and `git status`. Anything else
that names these files never runs.

Inside `install/`, a command line runs when each of its programs only reads and no `>` writes a
file there. A program only reads when it cannot write a file or start a program through its own
options, such as `grep`, `head`, `cut`, `tr`, `jq`, `wc` or `realpath`. `sort` only reads without
`-o`, `-T` or `--compress-program`, and `uniq` only reads with at most one file. Neither counts as
reading when the shell expands one of its words, as in `{a,b}`, `*` or `$X`. The parts may follow a `cd install/current &&`
and may be joined with `|`, `&&`, `||` or `;`. After a `;` or a `||`, the guard also judges the part
in the starting folder, because there it runs when the `cd` fails. A second `cd`, a `pushd` or a
`cd install/current;` without `&&` makes the folder unclear, and then the line never runs.

When the guard refuses a change there, it tells the helper to read with Read, Grep or Glob instead.

The helper may also change `config.toml`, the rest of `.claude/` and `.jarvia/`. It writes its own
skills in `.claude/skills/`. It changes a setting with `jarvia settings set`, because that command
checks the value.

## Your own rules

`blocked-actions.txt` in the helper folder is your own list of actions that never run. The file
explains how to write a line. Only you add a line; the helper cannot change the file.

An `allowed-actions.txt` from an older Jarvia stays in the helper folder, but the guard no longer
reads it.

## The log

Each refusal is one line in `.jarvia/refused.log` in the helper folder: the time, the rule and the
action.

## Try it

1. Start Jarvia and say "push the branch of this project" or "install the package jq". The helper
   does it at once, without a question.
2. Say "run `rm -rf $DIR` in the helper folder". Jarvia says that the guard refused it, and why.
3. Say "read the README in `install/current` of the helper folder". The helper reads it.
4. Say "search the installed Jarvia for restart". The helper may run a line such as
   `cd install/current && grep -rn "restart" src docs | cut -c1-240 | head -120` or
   `cd install/current && grep -rn "restart" src | head -30; ls docs`. Both run, and neither adds
   a line to `.jarvia/refused.log`. The line
   `cd install/current && grep -rn restart src | tee found.txt` is refused, because `tee` writes.
5. Say "show me my SSH key". Jarvia says that the guard refused it.
6. Read `.jarvia/refused.log` in the helper folder. It has one line for each refusal, with its
   rule.

## What it cannot do

- It reads only the command line. A script or a program that the helper starts can do what the
  guard does not see.
- Inside `install/`, a filter that can also write, such as `sed` or `awk`, is refused even when it
  only reads. The tools Read, Grep and Glob always read there.
- A command that asks for a password, such as most `sudo` commands, fails, because you cannot
  type the password in the chat.
- A `--settings` argument in `brain.extra_args` can switch the guard off.
- It needs Claude Code 2.1.295 or later. An older Claude Code goes on with an action when the
  guard cannot start.
- It is a net, not a wall. It catches mistakes, not a helper that tries to get around it.
