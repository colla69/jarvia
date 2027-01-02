# The connection

In `jarvia run`, you can connect to one session. From then on, what you say or type goes to that
session, and Jarvia reads its replies to you, until you go back to Jarvia.

Jarvia never opens the session itself. The helper passes each line on with `SendMessage`, so the
session still runs in one place only.

## Connect

Click the card of the session in the left column of the window, or ask Jarvia in your own words,
such as "Jarvia, connect me to the alpha session". Then:

- the card gets a teal border,
- the session fills the middle of the window, as in a chat program; see below,
- when you asked by voice, Jarvia says `Connected to alpha, sir.`, with the address from
  `[character]`.

A click in the window gets no sentence: the window shows the change. A change that the helper
made on your spoken wish is said. The sentence is no line of any thread.

Jarvia says the sentence about one and a half seconds after the change. When the helper changes
the connection several times within that time, Jarvia says only where you ended. When you end
where the last sentence left you, Jarvia says nothing. The window still shows each change at once.

When you ask by voice, the helper runs `jarvia connect "alpha"`. The name must fit exactly one card
on the board; case, spaces, dashes and underscores do not count. Otherwise Jarvia names the
sessions that exist.

## While connected

Each of your lines goes to that session. The whole talk keeps it as `You to alpha: ...`. The
helper marks the card as working and waits for the reply. Jarvia says the reply as the session
wrote it, in sentences that can be spoken, and adds nothing of its own.

While you are connected, the middle of the window is that session and nothing else:

1. At the top, the top bar: the small orb and the session name, such as `alpha`, on the left,
   the two menus of the model and the effort and the button `Back to Jarvia` on the right. While
   Jarvia hears or speaks, the state word, such as `LISTENING`, stands right of the name, so you
   see that the voice works.
2. Below it the conversation of the session, over the whole height down to the input line: what
   it said before you connected, and what it does while it works. New text appears within about
   a second after the session wrote it.
3. The input line with its buttons. A typed line goes to the session.

Jarvia's whole talk is hidden. After `Back to Jarvia`, it is as before. The right column stays as it was; the
connection opens no thread there. A click on another card changes the session at once.

### The model of the session

While you are connected, the two menus in the top bar belong to that session, not to Jarvia. The
model menu shows the model of the newest answer in the conversation, such as
`claude-sonnet-5-5`. Before the first answer, or for a session whose text is not on this machine,
it shows `?`. The conversation does not say how hard the session thinks, so the effort menu
shows `?`. Jarvia never guesses.

For a session in a Konsole tab of this machine, on Linux, you can choose from both menus. The
first entry is what the session has now. Below it stand `opus` to `fable`, and `low` to `max`.
A choice types `/model` or `/effort` into that tab, with the same checks as "use sonnet here",
and the window shows Jarvia's line about it. A chosen model shows with `…` behind it, such as
`sonnet …`, until the next answer of the session names its model. A chosen effort keeps its `…`,
because no answer names the effort. While Jarvia types, both menus are greyed out.

For every other session, both menus are greyed out, and their tooltip names `/model` in the
terminal and the model menu of the Claude app. This is where you change the model and the effort:

| Kind of session | Where you change the model and the effort |
|---|---|
| a session in a Konsole tab of this machine, on Linux | the menus, or say "use sonnet here" or "think harder here"; Jarvia types `/model` or `/effort` into that tab; see [sessions](sessions.md#the-model-and-the-effort-of-a-session) |
| a session in another terminal of this machine | `/model` and `/effort` in that terminal |
| a Remote Control session that you started in a terminal | the model menu of the Claude app, or `/model` in its terminal |
| a session that Jarvia opened | the model menu of the Claude app; the session has no terminal |
| a session of the Claude app or the desktop program | the Claude app or the desktop program |

To give a new session a model, open it with one; see
[sessions](sessions.md#the-model-and-the-effort-of-a-session). After `Back to Jarvia`, the menus
show Jarvia's own choice again, and you can change it.

The lines of the session look so:

| Line | Where | Name above it |
|---|---|---|
| what you typed in the session itself | right | `You` |
| a line that came from another session, such as yours through Jarvia | right | `Through Jarvia` |
| the full answer of the session; a code block shows in a fixed-width font | left | the session name |
| the tool calls of the session, one short line for each run, such as `3 steps, last: Edit: src/example.py` | middle | none |

Jarvia only reads the file where Claude Code keeps the conversation of the session. It never
writes to it and never copies the text anywhere else. A background session and a session of
another machine have no such file here. For them, the middle says
`The full text of alpha is not on this machine. This is what went through Jarvia.`, and below it
the lines of the thread `session alpha`, in the same full height.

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
`I cannot sort your words while you are connected, so every line goes to the session. Click
Back to Jarvia to come back.`, and everything else works as before.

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

Click `Back to Jarvia`. Jarvia's whole talk comes back, and Jarvia says nothing. You can also
say it in your own words, such as "go back to Jarvia" or "that is all for alpha", or ask the
helper to go back; it runs `jarvia connect back`. Then Jarvia says `Back with me, sir.`

When the connected session ends or leaves the board, the connection ends by itself within a
second or two, and Jarvia says `alpha is gone. Back with me, sir.`

A connection does not survive a restart of Jarvia.

## Try it

1. Start a Claude Code session and name it `alpha`. Run `jarvia run`, open the window and ask
   "what is running?". The card `alpha` appears on the left.
2. Click the card. It gets a teal border. The top bar shows the small orb, `alpha` and
   `Back to Jarvia`, and the conversation of `alpha` fills the rest of the middle down to the
   input line. Jarvia's whole talk is gone. The right column does not change. Jarvia says
   nothing.
3. Scroll through the whole conversation of `alpha`. Type "What are you working on?" and press
   Enter. After a while, Jarvia reads the reply of `alpha`.
4. Speak while connected. `LISTENING` appears in the top bar right of `alpha`.
5. Start a second session named `beta`, and click its card. The middle shows `beta` at once,
   without a stop at Jarvia.
6. Click `Back to Jarvia`. The window looks as before the connection, and Jarvia says nothing.
   The whole talk shows `You to alpha: What are you working on?`. Open the thread `session alpha`
   on the right: it has no line `Connected to alpha, sir.`
7. Say or type "connect me to the alpha session". The same as in step 2 happens, and Jarvia says
   `Connected to alpha, sir.`
8. Connect again, then run `jarvia board remove alpha` in a terminal. Within 2 seconds, Jarvia
   says `alpha is gone. Back with me, sir.`
9. Connect to `alpha` again. Say or type "run the tests again".
10. Say "go back to Jarvia". Jarvia says `Back with me, sir.`, and the whole talk comes back.
    It shows `You to alpha: run the tests again`.
11. Connect to `alpha` and say "now connect me to beta". The teal border moves to `beta`, and
    Jarvia says `Connected to beta, sir.`
12. While connected, say "Jarvia, how late is it?". Jarvia answers itself, and you stay
    connected.
13. Set `enabled = false` under `[router]` and restart Jarvia. Connected, "go back to Jarvia"
    now goes to the session.
14. In the session `alpha` itself, type a few lines and let it answer. Then click its card in
    Jarvia's window. The middle shows the earlier conversation of `alpha`, with your lines on the
    right under `You`.
15. Type "Show me the command that runs the tests, in a code block." and press Enter. Within a
    few seconds the line shows on the right under `Through Jarvia`, and the full reply of `alpha`
    follows on the left, with the command in a fixed-width font.
16. Type "Run the tests." While `alpha` works, a line such as `1 step: Bash: Run the tests`
    appears in the middle and grows as `alpha` takes more steps.
17. Start a background session and connect to it. The middle says
    `The full text of NAME is not on this machine. This is what went through Jarvia.`, with the
    lines of its thread below, over the whole height.
18. Run `alpha` in a terminal that is not Konsole, or on macOS, and connect to it. Before it has
    answered, both menus in the top bar show `?`, greyed out. Once the conversation shows an
    answer, the model menu shows its model, such as `claude-opus-5-5`. Hold the mouse over it:
    the tooltip says that Jarvia cannot change it, and where you can.
19. In the terminal of `alpha`, type `/model sonnet` and ask it something. Within a few seconds
    of the answer, the model menu shows a Sonnet model.
20. Click `Back to Jarvia`. The menus show Jarvia's own model and effort again, and you can
    choose from them.
21. On Linux, run `alpha` in a Konsole tab, connect to it, and say "use haiku here" while it
    waits. Jarvia types `/model haiku` into that tab, and after the next answer the model menu
    shows a Haiku model.
22. Still connected to `alpha` in Konsole, open the model menu. It starts with the model of the
    newest answer, then `opus` to `fable`. Choose `sonnet` while `alpha` waits. The window says
    that Jarvia typed `/model sonnet` into alpha, and the menu shows `sonnet …`. Ask `alpha`
    something: after the answer, the menu shows a Sonnet model without `…`.
23. Choose `high` in the effort menu. The menu shows `high …`, and the tab of `alpha` shows
    `/effort high`.
24. Type `hello` into the input line of `alpha` without Enter, and choose `haiku`. The window says
    that the input line holds text, the menu keeps its model, and the line still reads `hello`.
25. Connect to a session that Jarvia opened. Both menus are greyed out.

## What it cannot do

- Every line takes the way through the helper session, so an answer takes longer than in the
  session's own window.
- Code and tables in a reply are not read. Jarvia says in a few words that it left them out.
- The model can guess wrong. So the window always shows who you are connected to, and a click on
  `Back to Jarvia` always brings you back.
- While connected, the window shows none of Jarvia's own talk, only the small orb and the state
  word in the top bar. A notice that Jarvia
  says meanwhile is heard, and stands in the whole talk after `Back to Jarvia`.
- Each line costs one small extra request to the model and a short wait, up to
  `timeout_seconds`: while connected to find its way, otherwise to find its thread.
- Book commands, such as "read on", still come first, before the model sees the line.
- A line that goes to Jarvia still goes through the helper session; only the routing is fast.
- `jarvia chat` has no connection.
- Only one session at a time.
- The full text exists only for an interactive session of this machine. For a background
  session and a session of another machine, the window shows what went through Jarvia.
- It shows the last 500 lines.
- It cannot stop a running answer, run a slash command, or send a picture to the session. It
  changes the model or the effort only of a session in a Konsole tab on Linux. For every other
  session, the menus in the top bar stay greyed out.
- It cannot see the effort of the connected session, and it sees its model only in an answer
  whose text is on this machine. A change with `/model` shows after the next answer.
- Only code blocks are formatted; other Markdown shows as typed.
- It reads a file of Claude Code that is not a documented interface; after a change of Claude
  Code it may show less.
