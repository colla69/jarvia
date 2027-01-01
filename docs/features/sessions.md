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
| `jarvia session open NAME` | Opens a session in the project NAME |
| `jarvia session list` | Names the sessions that Jarvia opened and that still run |
| `jarvia session stop NAME` | Stops one of them |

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

## What it cannot do

- By voice or command, it stops only sessions that Jarvia opened. Other sessions are only named
  and messaged. The bin on a card in [the window](desk.md#sessions-and-what-happened) stops any
  session of this machine.
- It finds only a project that is a folder directly inside a folder of `projects.txt`.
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
