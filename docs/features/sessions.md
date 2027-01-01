# Sessions

The helper names your running Claude Code sessions and sends them messages. It also opens and
stops sessions with Remote Control in your projects, and waits for a reply when you expect one.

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

## Opening and stopping

Say "open a session in alpha". Jarvia looks for a folder called `alpha` directly inside one of
the folders in `projects.txt` of the helper folder. Case, spaces, `-` and `_` do not count. It
starts `claude remote-control --name alpha` there, so you can also reach the session from the
Claude app. The session runs on after Jarvia ends, and it asks you before each action in the
usual way. Its output goes to `sessions/alpha.log` in the helper folder.

If no project fits, Jarvia names up to five with the closest names. If several fit, it asks which
one. If the session ends within 5 seconds, Jarvia says the last line of its log.

Say "stop the session in alpha" to stop one. The guard asks for your yes first.

| Command | What it does | The guard |
|---|---|---|
| `jarvia session open NAME` | Opens a session in the project NAME | lets it run |
| `jarvia session list` | Names the sessions that Jarvia opened and that still run | lets it run |
| `jarvia session stop NAME` | Stops one of them | asks for your yes |

Remote Control asks once whether to turn it on, and whether you trust a folder. Answer both by
running `claude remote-control` once in the project folder yourself.

## Try it

1. Put the folder that holds your projects into `projects.txt` of the helper folder, such as
   `~/code`, and make sure a project `alpha` is in it.
2. Run `claude remote-control` once in `~/code/alpha` and answer its questions.
3. Start Jarvia and say "open a session in alpha". Jarvia says `Opened a session in alpha.`
4. Say "which sessions did you open?". Jarvia names alpha.
5. Say "ask alpha what the last commit was". Jarvia says that the message is sent, and
   `Waiting for alpha` appears. When alpha answers, the line goes away, and Jarvia says the reply.
6. Say "open a session in alhpa". Jarvia says that no project is called that and names the
   closest ones.
7. Say "stop the session in alpha". Jarvia asks for a yes. Say "yes". Jarvia says
   `Stopped the session in alpha.`

## What it cannot do

- It stops only sessions that Jarvia opened. Other sessions are only named and messaged.
- It finds only a project that is a folder directly inside a folder of `projects.txt`.
- It cannot answer the first questions of Remote Control for you.
- It knows only what Claude Code reports about another session. It does not look into it.
- Open waits are forgotten when Jarvia starts again.
- A session that it opened asks for each action in that session, not through Jarvia.
