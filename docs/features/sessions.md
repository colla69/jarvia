# Sessions

The helper names your running Claude Code sessions and sends them messages. It also opens and
stops sessions with Remote Control in your projects, waits for a reply when you expect one, and
keeps a board of what each session does.

## Naming and messaging

Ask "which sessions are running?". The helper asks Claude Code for the sessions it can see and
names them. Say "tell alpha to run the tests" or "ask beta whether the build is green". If no
name fits, or several fit, the helper names the sessions and asks which one you mean. It never
guesses.

## Waiting for a reply

When the message is a question or a job whose result you want, the helper runs
`jarvia wait start alpha`. Jarvia then shows `Waiting for alpha, 3 min` below the prompt or above
the typing line. It says `Still waiting for alpha, 2 minutes now.` every `update_every_seconds`,
and after `ask_after_seconds` it asks once: `No answer from alpha after 15 minutes. Shall I keep
waiting?`. Say yes to wait on. Anything else ends the wait. When the reply comes, the helper ends
the wait and says the reply in a sentence or two.

| Command | What it does |
|---|---|
| `jarvia wait start NAME` | Starts a wait for the session NAME |
| `jarvia wait end NAME` | Ends it |
| `jarvia wait list` | Names the open waits |

```toml
[waiting]
update_every_seconds = 120   # 0 for never
ask_after_seconds = 900      # 0 for never
```

Each wait is a file in `waits/` in the helper folder.

## Typing from a session

A session on the same machine can pass a line that you type there to Jarvia. The message to the
helper session has these two lines, with the name of the sending session in place of NAME and
your line in place of LINE:

```text
The owner types to you from the session NAME instead of speaking.
The owner's line is: "LINE"
```

Jarvia does what the line asks, sends the answer to that session and says nothing aloud.

## Opening and stopping

Say "open a session in alpha". Jarvia looks for a folder called `alpha` directly inside one of
the folders in `projects.txt` of the helper folder, one folder per line, such as `~/code`. The
first look at the machine fills that file in, and you can change it at any time. Case, spaces,
`-` and `_` do not count in the name of a project. It
starts `claude remote-control --name alpha` there, so you can also reach the session from the
Claude app. The session runs on after Jarvia ends, and it asks you before each action in the
usual way. Its output goes to `sessions/alpha.log` in the helper folder.

If no project fits, Jarvia names up to five with the closest names. If several fit, it asks which
one. If the session ends within 5 seconds, Jarvia says the last line of its log.

Say "stop the session in alpha" to stop one. The guard lets all three commands run. The window
can also stop any session of this machine, with the bin on its card; see
[the desk](desk.md#sessions-and-what-happened).

| Command | What it does |
|---|---|
| `jarvia session open NAME [--model MODEL] [--effort EFFORT]` | Opens a session in the project NAME |
| `jarvia session list` | Names the sessions that Jarvia opened and that still run |
| `jarvia session stop NAME` | Stops one of them |
| `jarvia session model NAME [--model MODEL] [--effort EFFORT]` | Types `/model` or `/effort` into the Konsole tab of the session NAME; see below |

## The model and the effort of a session

Say "open a session in alpha with sonnet", or "open a session in alpha with opus and think
hard". The helper runs `jarvia session open alpha --model sonnet`, and Jarvia says
`Opened a session in alpha, on sonnet.` The model is `opus`, `sonnet`, `haiku`, `fable` or a full
model name. The effort is `low`, `medium`, `high` or `xhigh`; Claude Code takes no `max` from a
settings file. Without both, the session gets what Claude Code itself uses, and the command line
is the same as before.

`claude remote-control` has no `--model`, so Jarvia writes `sessions/alpha.settings.json` in the
helper folder, with the keys `model` and `effortLevel`, and starts
`claude remote-control --name alpha --settings` with that file. Jarvia removes the file when it
stops the session or finds that it has ended. This needs Claude Code 2.1.321 or later; an older one ends at once, and Jarvia says the
last line of its log.

Claude Code has no command that changes the model of another session that runs, and a message
with `/model` is read as text. A Remote Control session that starts again keeps the model that it
had, whatever its settings file says. So "use sonnet here" and "think harder here" change what
they can:

| Kind of session | See the model | Change it |
|---|---|---|
| Jarvia itself, not connected | the menus in the top bar | "use sonnet", "think harder", or the menus; see [settings](settings.md) |
| a new session that Jarvia opens | the menus, once connected | "open a session in alpha with sonnet" |
| a session that Jarvia opened and that runs | the menus, once connected | the model menu of the Claude app; the session has no terminal |
| a session in a Konsole tab of this machine, on Linux | the menus, once connected | the menus, or "use sonnet here" or "think harder here": Jarvia types `/model` or `/effort` into that tab |
| a session in another terminal of this machine | the menus, once connected | `/model` and `/effort` in that terminal |
| a session of the Claude app or the desktop program | the menus, once connected, when its text is on this machine | in the Claude app or the desktop program |

While you are connected, "use sonnet here" means the connected session. Without a connection and
without the name of a session, it means Jarvia itself. For another session, the helper runs
`jarvia session model NAME --model MODEL` or `--effort EFFORT`. The effort can also be `max`
here.

Jarvia types only when all of this holds, and it looks twice, the second time right before the
first key:

- `claude agents --json` names the session with a process and the status `idle`, so it neither
  works nor asks something.
- Going up from that process, Jarvia reaches Konsole, and exactly one tab of that Konsole has the
  session in front. The title of a tab counts for nothing.
- The input line of the session is empty. Jarvia reads the tab's text through Konsole's D-Bus.

The text goes straight into that one tab through Konsole's D-Bus, so no key reaches another
window and the focus stays where it is. After `jarvia screen stop`, it types nothing. When one
of the checks fails, it types nothing and says why in one sentence, such as
`alpha works or asks something, so I typed nothing. Ask again when it waits.` When it typed, it
says `I typed /model sonnet into alpha. Its next answer shows whether the change worked.`

Remote Control asks once whether to turn it on, and whether you trust a folder. Answer both by
running `claude remote-control` once in the project folder yourself.

## The board

Jarvia keeps a small board of your sessions: which exist, which work, which wait for you and
with what question, and which are done. The board lives in the folder `board/` of the helper
folder, with one file for each session.

Two sources fill it, without a question from you:

- **This machine.** Every 5 seconds, Jarvia runs `claude agents --json`. It reads the sessions
  and their state. It adds each session that it lists, as `idle`, and removes each one that it
  no longer lists. It leaves out its own helper and router sessions, and a background session
  that does not work. The helper's list does not bring those back.
- **The helper's list.** Right after the start, and then every 5 minutes while the window of
  `jarvia run` is open, Jarvia asks the helper to call `ListAgents` and run `jarvia board seen`.
  The list holds the sessions that the helper can see, which today are those of this machine.
  The helper also does this each time it looks at the sessions or hears from one. You do not
  hear these questions. When you speak while one runs, your answer waits until it ends. A name
  of Jarvia's own helper or router in that list gets no card.

The look at this machine also sets the state of each card:

- A session that works gets `working`.
- A session that works no more turns from `working` to `idle`.
- A question or a result that the helper wrote stays until the session works again. A `done`
  card stays `done`.

`[sessions]` in the settings changes both times, and 0 turns a source off.

Each session has one of these states:

| State | Meaning | Text |
|---|---|---|
| `asks` | the session waits for an approval or asks you something | the question |
| `working` | the session got a job or a question | none |
| `done` | the session replied | the result in one sentence |
| `idle` | the session exists, and nothing else is known | none |

`jarvia board list` prints one line for each session, what needs you first:

```text
alpha: asks - Shall I push the branch?
beta: working
gamma: done - The tests pass.
```

The other actions are for the helper session:

| Command | What it does |
|---|---|
| `jarvia board set "NAME" STATE [TEXT]` | gives the session a state, and a text for `asks` and `done` |
| `jarvia board seen "NAME1" "NAME2"` | keeps these sessions and those of this machine; a new one gets `idle`; Jarvia's own get no card |
| `jarvia board remove "NAME"` | takes the session off the board |

Each new conversation starts with an empty board, because the new helper session knows
nothing of the old one.

## Try it

1. Put the folder that holds your projects into `projects.txt` of the helper folder, such as
   `~/code`, and make sure a project `alpha` is in it.
2. Run `claude remote-control` once in `~/code/alpha` and answer its questions.
3. Start Jarvia and say "open a session in alpha". Jarvia says `Opened a session in alpha.`
4. Say "which sessions did you open?". Jarvia names alpha.
5. Say "ask alpha what the last commit was". Jarvia says that the message is sent, and
   `Waiting for alpha` appears. `jarvia board list` shows `alpha: working`. When alpha answers,
   the line goes away, Jarvia says the reply, and the board shows `alpha: done` with the result.
6. Say "open a session in alhpa". Jarvia says that no project is called that and names the
   closest ones.
7. Say "stop the session in alpha". Jarvia says `Stopped the session in alpha.` without a
   question.
8. In another Claude Code session on the same machine, let it send the two lines of
   [Typing from a session](#typing-from-a-session) to the helper session, with the line
   `what time is it`. The answer arrives in that session, and Jarvia says nothing.
9. Start `jarvia run` and open a Claude Code session on this machine. Within 10 seconds,
   `jarvia board list` shows it as `idle`. Close it, and within 10 seconds it is gone.
10. With `jarvia run` open, start a Claude Code session in a terminal and give it a long job.
    Within a few seconds its card shows `working`, and after the job it turns back to `idle`.
11. With `jarvia run` open for more than 5 minutes, the left column shows no card for Jarvia's
    own helper or router.
12. Stop alpha, and say "open a session in alpha with sonnet". Jarvia says
    `Opened a session in alpha, on sonnet.` `sessions/alpha.settings.json` in the helper folder
    holds `"model": "sonnet"`. Connect to alpha, ask it something, and the model menu in the top
    bar shows a Sonnet model, greyed out.
13. Say "open a session in beta with max effort". Jarvia says that a session it opens takes the
    effort low, medium, high or xhigh, and opens nothing.
14. While connected to alpha, say "use haiku here". The helper says that it cannot change the
    model of alpha and that you change it in the model menu of the Claude app. Jarvia's
    own menus do not change after `Back to Jarvia`.
15. On Linux, start a Claude Code session in a Konsole tab, name it `gamma`, and let it wait
    with an empty input line. Put the focus on another window. Say "connect me
    to gamma", then "use sonnet here". Jarvia says that it typed `/model sonnet` into gamma. The
    tab shows the change of the model, and the focus stayed on the other window. Ask gamma
    something: the model menu shows a Sonnet model.
16. Say "think harder here". Jarvia types `/effort high` or another level into gamma.
17. Type `hello` into the input line of gamma without Enter, and say "use haiku here". Jarvia
    says that the input line holds text, and the line still reads `hello`.
18. Give gamma a long job, and say "use haiku here" while it works. Jarvia says that gamma works
    or asks something, and types nothing.
19. Open a second tab in the same Konsole, and say "use haiku here" again once gamma waits. Only
    the tab of gamma gets the line.
20. Run `jarvia session model gamma --effort hardest`. It says which efforts exist, and types
    nothing.
21. Connect to gamma, and choose `haiku` in the model menu of the top bar. Jarvia types
    `/model haiku` into gamma, and the menu shows `haiku …` until gamma's next answer; see
    [the connection](connection.md#the-model-of-the-session).

## What it cannot do

- By voice or command, it stops only sessions that Jarvia opened. Other sessions are only named
  and messaged. The bin on a card in [the window](desk.md#sessions-and-what-happened) stops any
  session of this machine.
- It finds only a project that is a folder directly inside a folder of `projects.txt`.
- It changes the model or the effort of a session that runs only in a Konsole tab on Linux. Not
  of one that it opened, not in another terminal, and not on macOS.
- It needs a Konsole whose D-Bus gives the text of a tab (`getAllDisplayedText`). An older
  Konsole gets nothing typed.
- It reads the input line from the text of the tab. An input line whose text looks like the grey
  hint `Try "..."` counts as empty.
- The menus in the top bar show a model that Jarvia typed with `…`, until the next answer
  confirms it. An effort keeps its `…`, because no answer names the effort.
- A session that it opens cannot get the effort `max`.
- It cannot answer the first questions of Remote Control for you.
- It knows only what Claude Code reports about another session. It does not look into it.
- Open waits and the board are forgotten when Jarvia starts again.
- A session that it opened asks for each action in that session, not through Jarvia.
- The question and the result on a card are only as fresh as the helper's last look at the
  sessions. Only the helper writes them.
- It does not show a session that runs on another machine. The helper cannot list those.
- It does not show a background session that waits for you or is done. `claude` lists such a
  session for months, and says nothing that tells an old one from a new one.
- Each refresh by the helper costs a short turn of the helper session.
- The board does not say on which machine a session runs.
- Jarvia cannot check that you typed the line. Every session on the machine can send such a
  message, and the helper does what it asks, as for a spoken line. Only the guard's never-list
  stops it.
- A reply that another session sends later is spoken. It is not written to the session where you
  typed.
- A typed line and its answer do not appear in Jarvia's window.
