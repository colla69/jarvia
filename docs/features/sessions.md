# Sessions

Jarvia names your running Claude Code sessions, sends them messages, and opens and stops
sessions in your projects. The helper session does this with the `sessions` skill that Jarvia
hands to it.

## The board

Jarvia keeps a small board of your sessions: which exist, which work, which wait for you and
with what question, and which are done. The helper session fills it with `jarvia board` each
time it looks at the sessions or hears from one. The board lives in the folder `board/` of
the helper folder, with one file for each session.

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
| `jarvia board seen "NAME1" "NAME2"` | keeps exactly these sessions; a new one gets `idle` |
| `jarvia board remove "NAME"` | takes the session off the board |

Each new conversation starts with an empty board, because the new helper session knows
nothing of the old one.

## What it cannot do

- The board is only as fresh as the helper's last look at the sessions. A session that
  finished or asked something since then still shows its old state.
- A session that Jarvia never heard of is not on the board.
- Jarvia stops only the sessions that it opened itself.
