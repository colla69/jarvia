# Notices

Jarvia speaks up unasked: when a script tells it to, when Claude Code reports that a background
job finished, when a wait for another session goes on (see [sessions](sessions.md)), and when an
issue on GitHub gets a label that you watch. `jarvia chat` and `jarvia run` both say notices.

## `jarvia notify`

A script, a hook or a scheduled job can make Jarvia say something:

```sh
jarvia notify "The backup is done."
```

The command puts the text into `notices/` in the helper folder. If no Jarvia runs, the text waits
there for the next one. Another program can also write a file there itself: write `name.tmp`
first, then rename it to `name.txt`. Jarvia says the first 500 characters, on one line, and
deletes the file.

## What Jarvia said unasked

Jarvia adds every notice to `notices.log` in the helper folder. If your helper folder is older
than these files, add the lines `notices/`, `waits/` and `notices.log` to its `.gitignore`. Ask "what was that?" or "what did
I miss?", or choose `What did I miss?` in the menu of the tray icon, and the helper repeats them.

Jarvia also files each notice in a [thread](threads.md), after it said it:

- A notice of the GitHub watch goes to `updates`.
- A notice from `notices/` goes to `session NAME` if it names a session on the board, and to
  `updates` otherwise.
- A notice of a wait or of the helper goes to `session NAME` if it names a session on the board,
  and to `general` otherwise.

## The GitHub watch

Jarvia can watch repositories on GitHub and say when an issue or a pull request gets a label:

```toml
[watch]
repositories = ["ada/engine"]
labels = ["on-dev", "needs-input"]
every_seconds = 60            # 30 or more
```

A notice sounds like `engine: issue 12, Fix the login, is now on-dev.` For `needs-input`, it
ends with `needs you`. In the window, `issue 12` is a link to the issue on GitHub. Jarvia asks through the `gh` command, so install it and sign in with
`gh auth login` first. Jarvia never reads your login. It looks at the open pull requests and at
the newest 1000 issues of each repository.

The first round only notes the labels that are there. Only a label that comes later makes
Jarvia speak. If GitHub cannot be reached, Jarvia says so once and tries again in the next
round.

Jarvia keeps the labels of the last round in `.jarvia/github-watch.json` in the helper folder.
News from the time of a restart, such as an update of Jarvia, are told after it. More than 5 of
them become one notice, such as `engine: 7 issues are now on-dev: issue 12, issue 15, …`. A
notice waits in `.jarvia/github-notices/` until Jarvia says it, so a restart does not lose it.
After you add a repository or a label to `[watch]`, the first round only notes what it finds of them.

## Try it

1. Start `jarvia chat`.
2. In another terminal, run `jarvia notify "The backup is done."`. The chat says it within a
   second.
3. End the chat. Run `jarvia notify "Sent while you were away."`, then start the chat again. It
   says the text at the start.
4. Ask "what did I miss?". The helper repeats the notices of `notices.log`.
5. Run `jarvia thread show updates`. It lists both texts of steps 2 and 3.
6. Set `repositories` under `[watch]` to a repository of yours and restart Jarvia.
7. On GitHub, add the label `on-dev` to an issue there. Within `every_seconds`, Jarvia names the
   issue and the label.
8. End Jarvia. On GitHub, add `on-dev` to another issue, then start Jarvia again. Within
   `every_seconds`, it names that issue once.

## What it cannot do

- It says at most 500 characters of one notice.
- It does not speak when a label is removed, or for a label that was there at its first start.
- It misses a label that came and went again while Jarvia was off.
- It sees only the newest 1000 issues of a repository on GitHub.
- It watches GitHub only through `gh`, and only while Jarvia runs.
- It does not notice a file in `notices/` that ends in anything but `.txt`.
