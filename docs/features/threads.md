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

Today only the [notices](notices.md) go into the threads, after Jarvia said them. A thread keeps
its last 200 lines once it has more than 400. At each start, Jarvia deletes each thread without a
line in the last 7 days. The other threads stay across starts.

## `jarvia thread`

```sh
jarvia thread add "mail" notice "Two new mails from Ada."
jarvia thread list
jarvia thread show mail --lines 20
```

- `add TITLE WHO TEXT` adds one line. `WHO` is `owner`, `jarvia` or `notice`.
- `list` prints one line for each thread, the newest first: `TITLE  HH:MM  newest text`.
- `show TITLE` prints the last 20 lines, or as many as `--lines` says: `HH:MM who: text`.

## Try it

1. Run `jarvia thread add "mail" notice "Two new mails from Ada."`.
2. Run `jarvia thread show mail`. It prints the line with the time and `notice:`.
3. Run `jarvia thread list`. It shows `mail` with the time and the text.
4. Start `jarvia chat`. Run `jarvia board set "alpha" working`, then
   `jarvia notify "alpha is done."`. After Jarvia said it, `jarvia thread show "session alpha"`
   prints the notice.
5. Run `jarvia notify "The backup is done."`. After Jarvia said it, `jarvia thread show updates`
   prints it.

## What it cannot do

- It keeps neither what you said nor what Jarvia answered. Only the notices go in today.
- The window still shows `WHAT HAPPENED` from `notices.log`, not the threads.
- The helper does not read the threads yet.
- It files a notice in a session only if the notice names that session as whole words, and the
  session is on the board.
- It does not choose a topic thread for a notice by itself.
- A line holds at most 500 characters.
