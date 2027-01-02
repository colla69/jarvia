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
- The model also sees the last 4 lines of the talk, yours and Jarvia's, each with its thread. A
  line that names no topic of its own or points back, such as "and the answer?", "do that" or
  "one more thing", stays in the topic of the moment: the thread of the newest line of the talk.
  When the model is unsure, it picks that thread too. `general` is for small talk that follows
  nothing.
- When the model is off, too slow or gives an answer of no use, the line goes into `general`.
- A notice finds its session also by the start of the session's name. When the name ends in a
  part with a digit after a space, a dash or an underscore, the rest is its stem: `alpha-94` has
  the stem `alpha`, while `alpha` and `my-project` have none. A notice `alpha is done.` goes to
  `session alpha-94` when no whole name is in it and only one session has the stem `alpha`.
  With two such sessions, it goes where a notice without a name goes, and the tidy pass sorts
  it later.
- The first request after a new start, for the survey, is filed nowhere. Neither is a line that a
  book command or the router handles by itself, such as "read on" or "go back to Jarvia".
- The [tidy pass](#tidying) corrects the choice later.

## Tidying

Now and then, a model reads the threads and corrects them. It moves a line to the thread where
it belongs, merges two topic threads about the same thing, and renames a topic thread after what
it is about now. The open thread in the [window](desk.md) follows its new title.

- The model of `[tidy]` reads the last 40 lines of `general`, `updates` and the 12 topic threads
  with the newest lines. It sees `mail` and the session threads by title only, as places to move
  a line to.
- A pass runs at the start and then every `every_minutes`, only when a thread changed since the
  last pass. While the newest line is less than a minute old, it waits, so that it moves nothing
  in the middle of a talk.
- Jarvia checks each change that the model asks for, and drops each one that breaks a rule. A
  rename never touches `mail`, `updates`, `general` or a session thread, and a new title has one
  to four words in lower case.
- It never deletes a line. A thread without lines left after a move is gone.
- Without an answer within `timeout_seconds`, the pass changes nothing.
- `enabled = false` under `[tidy]` turns it off, and then no `claude` starts for it.

```toml
[tidy]
enabled = true
model = "sonnet"
every_minutes = 15
timeout_seconds = 120
```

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

The helper always sees the last exchange of the talk. When your newest line before this one and
Jarvia's answer are in another thread, and are younger than 10 minutes, they come first, so a
wrong thread does not hide what was just said:

```
[last exchange, thread: printer access]
10:16 you: Can you reach the printer?
10:16 Jarvia: Yes, it is online.
[thread: mail]
10:01 notice: Two new mails from Ada.
[now]
Where is the answer to my question?
```

For a thread without lines and no such exchange, it gets your line alone. It can read more with `jarvia thread show`,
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
10. Start `jarvia chat`. Run `jarvia board set "alpha-94" working`, then
    `jarvia notify "alpha is done."`. After Jarvia said it, `jarvia thread show "session alpha-94"`
    prints the notice.
11. Set `every_minutes = 1` under `[tidy]` and start `jarvia run`. Run
    `jarvia thread add "session alpha-94" notice "alpha-94 started."`, then
    `jarvia thread add general notice "alpha-94 finished the tests."`. Wait two minutes.
    `jarvia thread show "session alpha-94"` prints the second line too, and
    `jarvia thread show general` no longer holds it.
12. After step 1, so that `mail` exists, say in `jarvia chat` "can you reach the printer?", then
    "no thanks, one thing though", then "where is the answer to my question?". All three lines
    land in the same new topic thread, such as `printer access`, and the last answer is about the
    printer, not about a mail.

## What it cannot do

- The model can pick the wrong thread. The tidy pass can take a wrong decision too; move the
  line back by asking Jarvia.
- The tidy pass does not touch `mail` or take lines out of a session thread.
- The tidy pass never deletes a line. A thread that gets more than 400 lines from a move or a
  merge is still cut to its last 200, as after any new line.
- The tidy pass reads only the last 40 lines of a thread, so an old line stays where it is.
- The tidy pass cannot move a line to a session thread that has no line yet.
- There is no button or command that starts a pass by hand, and a pass cannot be undone.
- A line that you say about a session while not connected goes to `session NAME` only if the
  model picks it from the 12 newest threads; it cannot start a session thread by itself.
- The helper gets the last 8 lines, no summary of a long thread.
- The model sees only the last 4 lines of the talk. A line that points back further than that
  can still land in the wrong thread. The helper then sees only the last exchange, and only
  when it is younger than 10 minutes.
- It files a notice in a session at once only if the notice names that session, or the stem of
  only that session, as whole words, and the session is on the board.
- It does not choose a topic thread for a notice by itself.
- A line holds at most 500 characters.
- A deleted thread cannot be brought back. A single line cannot be deleted.
- An answer that was under way at a restart of `jarvia run` is not finished by itself, and the
  background jobs of the helper end with the restart.
- `jarvia chat` does not continue the last talk; it starts anew. The chat in the window starts
  empty after a restart.
