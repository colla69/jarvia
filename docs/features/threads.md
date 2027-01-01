# Threads

Jarvia keeps what happened in threads, so that it is clear what belongs together when you do
many things at once. A thread holds the lines of one context, in order:

- `mail` for the mail
- `updates` for the updates and the service notices
- `session NAME` for each session, such as `session alpha`
- `general` for everything else
- any other title for a topic of free talk

The threads are in `threads/` in the helper folder, one file for each thread. Git in the helper
folder ignores them. A title is the same title in any case, so `Mail` and `mail` are one thread.

## Who decides the thread

- A [notice](notices.md) goes in after Jarvia said it, into the thread of its source.
- The helper files what it does with the mail outside an answer in `mail`, and what a session
  reports or asks in `session NAME`.
- Each line that you say, and Jarvia's answer to it, go into one thread. While you are
  connected to a session, that is `session NAME`. Otherwise the fast model of `[router]` picks a
  thread from the 12 with the newest lines, `mail` or `updates`, or starts a new topic with a
  title of one to four words. See [connection](connection.md).
- When the model is off, too slow, unsure or gives an answer of no use, the line goes into
  `general`.
- The first request after a new start, for the survey, is filed nowhere. Neither is a line that a
  book command or the router handles by itself, such as "read on" or "go back to Jarvia".

## What the helper gets

With your line, the helper gets the last 8 lines of its thread, such as:

```
[thread: mail]
10:02 notice: Two new mails from Ada.
10:03 you: Read me the first one.
10:03 Jarvia: Ada asks for the figures by Friday.
[now]
Answer her that Friday works.
```

After a restart of `jarvia run`, the helper continues its last Claude Code session, so it
still knows what was said before, in all threads. `jarvia chat` starts a new session each time.
See [the desk](desk.md).

For a thread without lines, it gets your line alone. It can read more with `jarvia thread show`,
and it never reads a thread aloud unless you ask. When the status question is "what is going
on?", it also reads `jarvia thread list` and answers by context.

## How long a thread lasts

A thread keeps
its last 200 lines once it has more than 400. At each start, Jarvia deletes each thread without a
line in the last 7 days. The other threads stay across starts.

## `jarvia thread`

```sh
jarvia thread add "mail" notice "Two new mails from Ada."
jarvia thread list
jarvia thread show mail --lines 20
jarvia thread delete "session alpha"
```

- `add TITLE WHO TEXT` adds one line. `WHO` is `owner`, `jarvia` or `notice`.
- `list` prints one line for each thread, the newest first: `TITLE  HH:MM  newest text`.
- `show TITLE` prints the last 20 lines, or as many as `--lines` says: `HH:MM who: text`.
- `delete TITLE` removes the thread and all its lines for good, and prints nothing. Without such
  a thread, it does nothing. The helper runs it when you ask it to delete a thread, and the
  [window](desk.md) has a bin button for it.

## Try it

1. Run `jarvia thread add "mail" notice "Two new mails from Ada."`.
2. Run `jarvia thread show mail`. It prints the line with the time and `notice:`.
3. Run `jarvia thread list`. It shows `mail` with the time and the text.
4. Start `jarvia chat`. Run `jarvia board set "alpha" working`, then
   `jarvia notify "alpha is done."`. After Jarvia said it, `jarvia thread show "session alpha"`
   prints the notice.
5. Run `jarvia notify "The backup is done."`. After Jarvia said it, `jarvia thread show updates`
   prints it.
6. After step 4, so that the thread `session alpha` exists, say in `jarvia chat` "read me the
   mail from Ada", then "what does alpha do?", then "answer her that Friday works".
   `jarvia thread show mail` holds the first and the third line with Jarvia's answers, and
   `jarvia thread show "session alpha"` holds the second. Without an existing `session alpha`,
   the second line goes to `general` or a new topic.
7. Set `enabled = false` under `[router]` and restart `jarvia chat`. Say anything.
   `jarvia thread show general` holds your line and the answer.
8. Run `jarvia thread delete mail`. It prints nothing, and `jarvia thread list` no longer shows
   `mail`.
9. In `jarvia run`, type "remember the word blorptangle". Quit Jarvia from the tray menu and run
   `jarvia run` again. Type "which word did I ask you to remember?". Jarvia answers
   `blorptangle`.

## What it cannot do

- The model can pick the wrong thread. A line cannot be moved to another thread afterwards, and
  threads cannot be merged or renamed.
- A line that you say about a session while not connected goes to `session NAME` only if the
  model picks it from the 12 newest threads; it cannot start a session thread by itself.
- The helper gets the last 8 lines, no summary of a long thread.
- It files a notice in a session only if the notice names that session as whole words, and the
  session is on the board.
- It does not choose a topic thread for a notice by itself.
- A line holds at most 500 characters.
- A deleted thread cannot be brought back. A single line cannot be deleted.
- An answer that was under way at a restart of `jarvia run` is not finished by itself, and the
  background jobs of the helper end with the restart.
- `jarvia chat` does not continue the last talk; it starts anew. The chat in the window starts
  empty after a restart.
