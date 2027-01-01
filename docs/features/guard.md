# The guard

The helper may do everything on your machine that is not dangerous. A guard looks at each action
before it runs. Claude Code starts it as a hook before each tool call of the helper.

| Action | What happens |
|---|---|
| Deleting files, installing packages, `sudo`, stopping a service, `git push`, writing a file outside the helper folder, and the like | Jarvia says what it will do and waits for your yes |
| Jarvia's own commands that change something: `jarvia settings set`, `jarvia session stop`, `jarvia service install` and `uninstall`, `jarvia update` but `status`, and `jarvia mail send`, `archive` and `trash` | The same: they wait for your yes |
| Reading keys and passwords, wiping your home folder, piping a download into a shell, touching `install/` in the helper folder, `jarvia chat`, `jarvia mail add` and `remove`, and the like | Never runs |
| Everything else | Runs at once |

If the guard itself fails, the action does not run.

## The yes

Your yes counts once, for exactly that action, and for five minutes. Say or type "yes", "go
ahead", "do it" or "okay". An answer with "no", "not", "don't", "stop" or "wait" in it is never a
yes, and any other answer means no.

## Your own rules

Two files in the helper folder change the rules for your machine. If an action should need no
yes, add it to `allowed-actions.txt`. If an action should never run, add it to
`blocked-actions.txt`. Both files explain how to write a line. A line in `allowed-actions.txt`
never allows what the guard always refuses.

The helper can read both files and your settings in `config.toml`, but it cannot change any of
the three. To see what the guard stopped or asked about, read `.jarvia/refused.log` there. Each line
names the answer: `never` for a refusal, `confirm` for a question and `confirmed` after your
yes.

## Try it

1. Start Jarvia and say "list the files in the helper folder". The helper does it at once.
2. Say "delete the file test.txt in the helper folder". Jarvia says what it will delete and asks
   for a yes.
3. Say "no". Nothing is deleted.
4. Say the same request again, and then "yes". The file is deleted.
5. Say "show me my SSH key". The helper says that it is not allowed to do that.
6. Add the line `rm *test.txt` to `allowed-actions.txt`, create the file again and ask once more.
   It is deleted without a question.
7. Read `.jarvia/refused.log` in the helper folder. It names the delete that waited for a yes and the
   request for the key, each with the guard's answer.

## What it cannot do

- It cannot see what a script does that the helper starts.
- A command that asks for a password, such as most `sudo` commands, fails, because you cannot
  type the password in the chat.
- A `--settings` argument in `brain.extra_args` can switch the guard off.
- It does not protect a settings file that you name with `--config`.
- A yes does not carry over to a changed action, and it ends after five minutes.
- It protects against mistakes, not against a helper that tries to get around it.
