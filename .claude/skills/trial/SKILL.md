---
name: trial
description: Try a feature of Jarvia that is on `dev`. Run the steps of its `## Try it` section that need no headset, and hand the owner only the steps that need their ears, voice or eyes. Use when the owner says "try issue 53", "trial the books feature", "what is left to try", "is this ready for main", or asks whether a feature on `dev` works. Not for writing or fixing code.
---

# Trial

An issue with the label `on-dev` stays open until somebody has tried its feature. You try what a
session can try, so that the owner tries only what needs a person.

## Rules

- Never report a step as passed unless you ran it and saw the result that the page names.
- Never use the owner's helper folder, `~/jarvia-helper`. Its settings, bookmarks, mail accounts
  and sessions are real. Every `jarvia` command of a trial runs with `JARVIA_HOME` set to the
  trial folder.
- Never start `jarvia run`, `jarvia show`, `jarvia service` or `jarvia update`. Jarvia runs once
  for each user, so these reach the Jarvia that the owner uses, or change what starts at login.
- Never change the sound of the system, and never open a Claude Code session of the owner.
- Do not change a label, close an issue or merge anything. The owner releases `dev`.
- Do not fix what fails. A failure becomes an issue for the workers, after the owner's yes.

## 1. Find what to try

1. If the owner named no issue and no feature, run
   `gh issue list --label on-dev --state open --limit 100`, show the list oldest first, and ask
   which one to try. Then stop until the owner answers.
2. Read the issue with `gh issue view <number>`.
3. Find the feature page. The section `## Docs` of the issue names it. If the issue names none,
   take the page from `docs/features/README.md`.
4. Read the page to the end. The steps to try are under `## Try it`. If the issue describes
   behaviour that no step covers, add a step of your own for it and mark it as yours.

## 2. Get the code of `dev`

1. Run `git status --short`. If it prints a change, stop and tell the owner: a trial must not run
   on changed files.
2. Run `git branch --show-current` and note the branch that it prints. If it prints nothing, the
   checkout is on no branch: run `git rev-parse HEAD` and note the commit instead. Section 7
   switches back to what you noted.
3. Run `git fetch origin`, then `git switch --detach origin/dev`.
4. Run `scripts/setup.sh`.

## 3. Make the trial folder

1. Choose a path for the trial folder that does not exist yet, outside the repository, in the
   scratchpad of the session if it has one. Do not create the folder: Jarvia creates it in
   step 3, and Jarvia writes nothing into a folder that exists already.
2. Start every `jarvia` command as `JARVIA_HOME=<trial folder> .venv/bin/jarvia ...`.
3. Run `JARVIA_HOME=<trial folder> .venv/bin/jarvia chat </dev/null` once. It prints
   "Created the helper folder" and ends. If it does not print that, stop and tell the owner.
4. In `CLAUDE.md` of the trial folder, replace the line `Not surveyed yet.` with
   `A trial folder for one test. No survey is needed.` Without this, Jarvia looks around the
   machine and asks its first-start questions at every start, and your lines get lost in them.
   If the feature on trial is the first start itself, leave the line as it is.
5. If the feature needs data, such as books or settings, put sample data into the trial folder:
   write a small file yourself and set the setting with `jarvia settings set`. Never copy the
   owner's own data.

## 4. Sort the steps

| The step | Who tries it |
|---|---|
| A `jarvia` command with printed output | You |
| A file that Jarvia writes | You |
| A line that the owner says, in a feature that does not depend on sound | You, as a typed line in `jarvia chat` |
| Hearing a voice, speaking into the headset, a sound device | The owner |
| The tray icon, the window, a click | The owner |
| A restart of the running Jarvia, the start at login, the installed copy | The owner |
| The owner's own mail, library or sessions | The owner |

To type lines, pipe them, one line for each thing to say:

```bash
printf 'read the time machine\npause\nwhere are we\n' | JARVIA_HOME=<trial folder> .venv/bin/jarvia chat
```

The chat starts the real `claude` command and ends when the lines are used up. If a step needs
time between two lines, such as a book that reads on, put `sleep` between them:
`{ echo 'read the time machine'; sleep 20; echo 'pause'; } | ...`.

## 5. Try

Run each of your steps in the order of the page. For each one, keep the command and the part of
the output that shows the result. If a step fails, go on with the next one that does not depend
on it.

## 6. Report

Write the report in this form, and leave out a part that is empty:

```
Trial of #53, read a book aloud (docs/features/books.md)

Tried here: 4 of 7 steps
1. Passed: `jarvia book list` printed 3 books and the count.
4. Failed: "pause" went to the helper. The page says the reading pauses.
   Output: <the lines that show it>

Left for you
5. Say "back 2 sentences", then "continue reading". Jarvia goes on two sentences earlier.
7. Restart Jarvia and say "continue reading". Jarvia goes on where it stopped.

Not tried: step 6, because it depends on step 4.
```

Each line under "Left for you" says what to do and what to expect, so that the owner needs no
other page.

## 7. After the report

1. Remove the trial folder and stop every program that you started.
2. Switch back to what you noted in section 2: run `git switch <branch>` for a branch, or
   `git switch --detach <commit>` for a commit. If that is not the branch `dev`, run
   `scripts/setup.sh` again, so that `.venv` fits its code.
3. If a step failed, offer one issue for each failure. After the owner's yes, write it with the
   label `agent-ready`, as the skill `craft-shipping:agent-issues` says.
4. If a step of the page is wrong, although the feature works, say so. The page gets an issue
   too.
