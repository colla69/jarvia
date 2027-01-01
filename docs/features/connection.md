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
- Jarvia says `Connected, sir.`, with the address from `[character]`.

When you ask by voice, the helper runs `jarvia connect "alpha"`. The name must fit exactly one card
on the board; case, spaces, dashes and underscores do not count. Otherwise Jarvia names the
sessions that exist.

## While connected

Each of your lines goes to that session. The whole talk shows it as `You to alpha: ...`. The
helper marks the card as working and waits for the reply. Jarvia says the reply as the session
wrote it, in sentences that can be spoken, and adds nothing of its own.

A click on `yes` or `no` under the question of a session still goes to the session that asked,
not to the connected one. It shows as `You: Answer for beta: yes`.

## Back

Click `Back to Jarvia`, or click the orb. Jarvia says `Back with me, sir.`, and the orb grows
again. You can also ask the helper to go back; it runs `jarvia connect back`.

When the connected session ends or leaves the board, the connection ends by itself within a
second or two, and Jarvia says `alpha is gone. Back with me, sir.`

A connection does not survive a restart of Jarvia.

## Try it

1. Start a Claude Code session and name it `alpha`. Run `jarvia run`, open the window and ask
   "what is running?". The card `alpha` appears on the left.
2. Click the card. It gets a teal border, the orb shrinks, `Connected to alpha` appears, and
   Jarvia says `Connected, sir.`
3. Type "What are you working on?" and press Enter. `Whole talk` shows
   `You to alpha: What are you working on?`. After a while, Jarvia reads the reply of `alpha`.
4. Click `Back to Jarvia`. Jarvia says `Back with me, sir.`, and the orb grows again.
5. Say or type "connect me to the alpha session". The same as in step 2 happens.
6. Click the orb. You are back with Jarvia.
7. Connect again, then run `jarvia board remove alpha` in a terminal. Within 2 seconds, Jarvia
   says `alpha is gone. Back with me, sir.`

## What it cannot do

- Every line takes the way through the helper session, so an answer takes longer than in the
  session's own window.
- Code and tables in a reply are not read. Jarvia says in a few words that it left them out.
- Going back by voice while connected does not work yet; the line would go to the session. Click
  `Back to Jarvia` or the orb. This comes with the next issue.
- `jarvia chat` has no connection.
- Only one session at a time.
