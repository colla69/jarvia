# The connection

In `jarvia run`, you can connect to one session. From then on, what you say or type goes to that
session, and Jarvia reads its replies to you, until you go back to Jarvia.

Jarvia never opens the session itself. The helper passes each line on with `SendMessage`, so the
session still runs in one place only.

## Connect

Click the card of the session in the left column of the window, or ask Jarvia in your own words,
such as "Jarvia, connect me to the alpha session". Then:

- the card gets a teal border,
- the orb shrinks to half its size,
- above your words stands `Connected to alpha`, with the button `Back to Jarvia`,
- Jarvia says `Connected to alpha, sir.`, with the address from `[character]`.

Jarvia says the sentence about one and a half seconds after the change. When you click through
several cards within that time, Jarvia says only where you ended. When you end where the last
sentence left you, such as after a connect and a quick click back, Jarvia says nothing. The window
still shows each change at once.

When you ask by voice, the helper runs `jarvia connect "alpha"`. The name must fit exactly one card
on the board; case, spaces, dashes and underscores do not count. Otherwise Jarvia names the
sessions that exist.

## While connected

Each of your lines goes to that session. The whole talk shows it as `You to alpha: ...`. The
helper marks the card as working and waits for the reply. Jarvia says the reply as the session
wrote it, in sentences that can be spoken, and adds nothing of its own.

A click on `yes` or `no` under the question of a session still goes to the session that asked,
not to the connected one. It shows as `You: Answer for beta: yes`.

## Where a line goes

While you are connected, a small, fast model reads each line first and decides where it goes.
You use your own words; none of the examples is a fixed phrase.

| Route | What happens | Example |
|---|---|---|
| `session` | the line goes to the connected session | "run the tests again" |
| `back` | the connection ends | "go back to Jarvia", "that is all for alpha" |
| `connect` | you are connected to another session on the board | "now connect me to beta" |
| `jarvia` | this one line goes to Jarvia itself; the connection stays | "Jarvia, how late is it?" |

When the model is unsure, does not answer in time, or answers something unreadable, the line goes
to the session. A `connect` to a name that fits no card, or several, also goes to the session.

The same model has a second question: which [thread](threads.md) a line belongs to. It gets that
question for each line that does not go to a connected session, also in `jarvia chat`. A line for
the connected session goes to the thread `session NAME` without a question.

The model runs in one `claude` command that Jarvia starts once, with no tools, no MCP servers, no
skills, and none of your own settings, plugins or `CLAUDE.md`. When it cannot start, the window
says
`I cannot sort your words while you are connected, so every line goes to the session. Click the
orb to come back.`, and everything else works as before.

The settings, in `config.toml`:

```toml
[router]
# false sends every line to the session; then you go back with a click. It also files all talk
# in the thread `general`.
enabled = true
# The model that `claude --model` gets.
model = "haiku"
# Without an answer in this many seconds, the line goes to the session. From 0.5 to 30.
timeout_seconds = 3.0
```

The router uses the command of `[brain]`, `command`.

## Back

Click `Back to Jarvia`, or click the orb. Jarvia says `Back with me, sir.`, and the orb grows
again. You can also say it in your own words, such as "go back to Jarvia" or "that is all for
alpha". You can also ask the helper to go back; it runs `jarvia connect back`.

When the connected session ends or leaves the board, the connection ends by itself within a
second or two, and Jarvia says `alpha is gone. Back with me, sir.`

A connection does not survive a restart of Jarvia.

## Try it

1. Start a Claude Code session and name it `alpha`. Run `jarvia run`, open the window and ask
   "what is running?". The card `alpha` appears on the left.
2. Click the card. It gets a teal border, the orb shrinks, `Connected to alpha` appears, and
   Jarvia says `Connected to alpha, sir.`
3. Type "What are you working on?" and press Enter. `Whole talk` shows
   `You to alpha: What are you working on?`. After a while, Jarvia reads the reply of `alpha`.
4. Click `Back to Jarvia`. Jarvia says `Back with me, sir.`, and the orb grows again.
5. Say or type "connect me to the alpha session". The same as in step 2 happens.
6. Click the orb. You are back with Jarvia.
7. Connect again, then run `jarvia board remove alpha` in a terminal. Within 2 seconds, Jarvia
   says `alpha is gone. Back with me, sir.`
8. Connect to `alpha` again. Say or type "run the tests again". `Whole talk` shows
   `You to alpha: run the tests again`.
9. Say "go back to Jarvia". Jarvia says `Back with me, sir.`, and the orb grows again.
10. Start a second session named `beta`. Connect to `alpha` and say "now connect me to beta". The
    teal border moves to `beta`, and Jarvia says `Connected to beta, sir.`
11. While connected, say "Jarvia, how late is it?". Jarvia answers itself, and you stay
    connected.
12. Set `enabled = false` under `[router]` and restart Jarvia. Connected, "go back to Jarvia"
    now goes to the session.
13. Start a third session named `gamma`. Click the cards `alpha`, `beta` and `gamma` within two
    seconds. Jarvia says one sentence: `Connected to gamma, sir.`

## What it cannot do

- Every line takes the way through the helper session, so an answer takes longer than in the
  session's own window.
- Code and tables in a reply are not read. Jarvia says in a few words that it left them out.
- The model can guess wrong. So the window always shows who you are connected to, and a click on
  the orb always brings you back.
- Each line costs one small extra request to the model and a short wait, up to
  `timeout_seconds`: while connected to find its way, otherwise to find its thread.
- Book commands, such as "read on", still come first, before the model sees the line.
- A line that goes to Jarvia still goes through the helper session; only the routing is fast.
- `jarvia chat` has no connection.
- Only one session at a time.
