# The desk

`jarvia run` keeps Jarvia in the background, with an icon in the system tray and a window that
you look at, not read. You type there as in `jarvia chat`. With [the voice](voice.md) on, you also
talk to it.

## After every start

Each time `jarvia run` starts, for whatever reason, Jarvia says one line: `I am back.`, or
another wording such as `Back again.`, picked at random. It stands
in the window as Jarvia's line. With the voice on, Jarvia speaks it as soon as the mouth is
ready. With the voice off, or when the mouth cannot speak, the line is only shown. New sound
settings while Jarvia runs do not bring the line again.

The helper continues its last talk, so you can go on in the middle of a topic. Jarvia keeps the
id of the helper's Claude Code session in `.jarvia/helper-session` in the helper folder, and
resumes that session after a restart, an update or a crash of the helper. If Claude Code no longer
has that session, the helper answers in a new one. `jarvia chat` always starts a new talk, as it
can run beside `jarvia run`.

## The tray icon

The icon is a circle with the letter J. Its colour shows the state, and its tooltip names it:

| Colour | State |
|---|---|
| Blue | waiting for you |
| Yellow | thinking |
| Green | answering, while you hear Jarvia |
| Teal | listening |
| Purple | said something while the window was hidden |
| Red | the brain could not be started or died |

A left click opens or hides the window. The menu has `Open`, `What did I miss?`,
`Open the helper folder` and `Quit`. `What did I miss?` opens the window and asks that question.
Only `Quit` ends Jarvia. An answer that is under way gets 10 seconds to end.

## The window

From top to bottom:

1. **The top bar.** On the left a small orb, 24 pixels in each state, that shows what Jarvia does.
   Right of it the name, `Jarvia`, or the session name while you are connected, and the state in
   one word, in the colour of the orb: `LISTENING`, `THINKING` or `SPEAKING`. Nothing stands
   there while Jarvia waits for you. On the right two small menus, for the model and the effort
   of the helper, and `Back to Jarvia`, only while connected.
   - Each menu starts with `Default`. The model menu lists `opus`, `sonnet`, `haiku` and `fable`,
     and the value of `brain.model` when it is another one. The effort menu lists `low` to `max`.
   - A choice writes `brain.model` or `brain.effort` in `config.toml`. The helper uses it before
     the next question, in the same session. The menus always show what the file holds, also after
     a change by voice.
   - The tooltip of the model menu names the model that really answers, such as
     `claude-sonnet-5-5`.
   - The first answer after a change of the model can take longer and cost more.
   - While connected, the menus show the model of that session, or `?`. They change a session
     in a Konsole tab on Linux, and are greyed out for every other session; see
     [the connection](connection.md#the-model-of-the-session).
2. **The whole talk**, as a chat, over all the height that is left. Your lines stand
   on the right, Jarvia's on the left, and above the first line of each speaker stand the name
   and the time, small and grey. Jarvia's lines stand as plain text on the window's background.
   Your lines have only a faint hint of blue behind them, as wide as the chat less a margin on the
   left. The newest line is at the bottom, and the view goes there
   when a new line comes; while nothing new comes, it stays where you scrolled. While you speak,
   the last line on the right shows the words heard so far, in italics, on an even fainter blue,
   followed by `…`. When you finish, it becomes your line. Jarvia's answer grows in one block on the left,
   one sentence per line, as it speaks; the answer stands there once.
3. **The waiting lines**, such as `Waiting for alpha, 3 min`.
4. **The waiting screenshots.** Paste a picture into the input line with the paste key of
   your system, and Jarvia saves it and shows a small preview here, with a `×` button
   (tooltip `Remove screenshot`) that removes it. Press Enter to send your line with all
   waiting pictures; with a picture, Enter also sends an empty line. The helper reads each
   picture from its file. The whole talk shows your line followed by
   `(1 screenshot)` or `(2 screenshots)`. If a picture cannot be saved, the note says
   `I could not save the screenshot.`
5. **The input line**, with small icon buttons beside it. Enter sends what you typed.
   Shift+Enter starts a new line, and Enter then sends all lines as one request. The field is
   one line high when it is empty, grows with the text up to five lines, and then scrolls;
   after Enter it is one line high again. The buttons stay at its bottom edge. A pasted text
   keeps its line breaks. Each button shows an icon and no
   text; its name is in the tooltip. With the voice on, two buttons stand right of the input line: the
   speaker (tooltip `Mute voice`) and the microphone (tooltip `Mute mic`). While the speaker is
   pressed, its icon turns red with a line through it, the tooltip reads `Voice off`, and Jarvia
   speaks nothing; each answer still stands in the window, and a sentence that is spoken at the
   press stops. While the microphone is pressed, its icon turns red with a line through it, the
   tooltip reads `Mic off`, and Jarvia drops all that the microphone hears; typing still works.
   A second press switches each one on again.

While you are [connected](connection.md) to a session, the middle is that session and nothing
else, as in a chat program. The top bar stays: the small orb, the session name such as `alpha`,
the state word while Jarvia hears or speaks, and `Back to Jarvia` on the right. Below it, the
conversation of the session fills the whole height down to the input line: its earlier text, its
full answers with code blocks in a fixed-width font, and one short line for its tool calls. The
whole talk is hidden until you go back; then it is as before. A click on a session card never freezes the
window: a long conversation shows its newest 50 lines at once, and the older ones appear above
them over the next moments.

The orb by state:

| State | Colour | Motion |
|---|---|---|
| Waiting for you, or a line you have not seen | blue-green, dim | still |
| Listening | light green | the ring grows and shrinks with the loudness of the microphone |
| Thinking | violet | a dashed ring turns slowly |
| Speaking | amber | the ring pulses evenly, about twice a second |
| Failed | red | still |

The orb, the word in the top bar and the tray icon show what Jarvia really does. Speaking means
that you hear Jarvia: the orb turns amber when the first sound plays, not when the text of a
sentence appears. With the headset off, the voice muted or `voice.enabled = false`, an answer
never shows `SPEAKING`. While the helper works on an answer and no sound plays, the orb shows
`THINKING`, also after the first sentences, such as "One moment". A notice that Jarvia speaks
shows `SPEAKING` for as long as you hear it. Between two sentences of one answer the orb stays
amber when the next one starts within half a second. Listening wins over speaking, and a failed
brain wins over both.

The orb paints itself only while the window is open and the orb moves.

## Sessions and what happened

Two columns stand beside the middle.

**Left: `SESSIONS`.** One card for each session on [the board](sessions.md#the-board), the
sessions that ask first. You do not need to ask for the list. Jarvia looks at the sessions of this
machine every 5 seconds, so a new one has a card within about 10 seconds, and a closed one loses
it as fast. The same look sets the card to `working` while the session works. A background
session that does not work gets no card. Jarvia also asks the helper for the sessions it can see right after the start,
and then every 5 minutes while the window is open. Jarvia's own helper and router get no card.
`[sessions]` in the [settings](settings.md) changes both times. A card
shows a dot, the session name and one small line:

| State | Dot | Small line |
|---|---|---|
| working | blue | `working, 4 min`, or `working, less than 1 min` |
| asks | amber, and the card has an amber border | `needs your answer` |
| done | green | `done` |
| idle | grey | nothing |

Without a session, the column says `No sessions yet.` A click on a card connects you to that
session; [the connection](connection.md) says what happens then.

Each card has a small bin button right of its name (`Stop and delete this session`). A click on
the bin stops nothing yet: the card asks `Stop and delete?` with `yes` and `no` in place of its
small line. `no` shows the card as before. `yes` first ends the connection if you are connected to
that session. Then Jarvia asks the session to stop when it runs on this machine, takes its card
off the board and deletes its thread `session NAME`. The threads `mail`, `updates`, `general` and
those of other sessions stay. A session that Jarvia cannot stop keeps its card and its thread, and
the note says `I could not stop alpha, so I left it on the list.` A session of another machine
loses its card and its thread, and the note says that it may come back. Jarvia's own helper and
router are never stopped this way. A click on the bin, on the question, on `yes` or on `no` does
not connect you to the session, and the question stays while the cards refresh.

At the foot of the column, under a thin line, stands a note about trouble that is not part of the
talk: a problem with the sound devices or the voice, a conversation that failed, or a desktop
without a tray. The note is never in the middle and never in the whole talk. The foot holds one
note at a time: a newer one, such as `My voice is back.`, takes the place of the one before.

**Right: `WHAT HAPPENED`.** One row for each [thread](threads.md): the mail, the updates and
service notices, each session, each topic and the general one. The thread with the newest line
stands on top. A row shows the title of the thread in bold, and under it the newest line with its
time, such as `14:07 alpha is done.` A long line is cut after two lines.

A click on a row opens that thread. Its last 30 lines then stand in place of the rows as a chat,
the newest at the bottom: your words on the right under `you` and the time, Jarvia's
on the left under `Jarvia` and the time, and a notice on the left under the time only. `back` shows the rows again. A
[connection](connection.md) to a session leaves this column as it was; it opens no thread. A thread that is deleted while it is open closes by itself.

Each row has a small bin button right of its title, and the open thread has one left of `back`.
A click on the bin deletes nothing yet: it asks `Delete?` with `yes` and `no`. `yes` removes the
thread and all its lines for good, also after a restart; `no` shows the bin again. The question
stays while the rows refresh, and a click on it does not open the thread.

Above the rows or the open thread stands the question of the first session that asks:
`alpha asks:`, the question, and the buttons `yes` and `no`. A click sends `Answer for alpha: yes`
(or `no`) as if you had typed it, and the helper passes it on.

Both columns read the board and the threads again every 2 seconds, only while the window is open.
A window narrower than 800 pixels hides both columns.

When Jarvia names an issue, a pull request or a page and knows its address, the name is a light
blue link in its lines of the whole talk and in an open thread. A web address
that stands in the text is a link too. A click opens it in your browser, and the tooltip shows the
address. The voice speaks only the name, never the address.

Closing the window or pressing Escape only hides it. When Jarvia says something while the window
is hidden, you get a desktop notification. A longer text is cut to 199 characters and `…`, and the
icon turns purple.

On a desktop without a system tray, the window stays open, and closing it or pressing Escape ends
Jarvia. The note at the foot of `SESSIONS` says so.

## One Jarvia per user

Only one Jarvia runs for each user. A second `jarvia run` shows the window of the first one,
prints `Jarvia is already running.` and ends. `jarvia show` brings the window to the front, ready
for typing. Put it on a keyboard shortcut of your desktop, with the full path to `jarvia`, such as
`/path/to/jarvia/.venv/bin/jarvia show`:

- **KDE Plasma:** open System Settings, then Keyboard, then Shortcuts. Choose `Add New`, then
  `Command or Script`, enter the command, and set a key.
- **macOS:** in the Shortcuts app, make a shortcut with the action `Run Shell Script` and the
  command as its text. In its details, choose `Add Keyboard Shortcut`.

To start Jarvia each time you log in, see [start at login](service.md).

The two find each other through a local socket of the system, not through a network port. Two
users on one machine each have their own Jarvia.

## `jarvia chat` in a terminal

Without a desktop, or when you prefer a terminal, run `jarvia chat`. Type a line and press Enter.
To stop, press Ctrl+D or Ctrl+C:

```text
You: which sessions are running?

Jarvia: One moment, sir.
Jarvia: There are three: alpha, beta and gamma.

You:
```

A line that Jarvia says while you type appears above your line, and your text stays. With piped
input or output, Jarvia prints only the answers, one per line. `jarvia chat` has no voice, no
tray icon and no window.

## Try it

1. Run `jarvia run`. The blue J appears in the tray.
2. Click the icon with the left button. The window opens with a small dim orb in the top bar,
   `Jarvia` right of it, and the whole talk below, down to the input line.
3. Type "what's up?" and press Enter. The icon turns yellow, the orb turns violet, `THINKING`
   stands in the top bar, and your line stands on the right on a faint blue, with `you` and the
   time above it.
4. When the answer comes, it grows on the left as plain text on the window's background, with no
   coloured band, one sentence per line. It stands there once. With the voice on, the orb turns amber and `SPEAKING` stands in the top bar only
   while you hear Jarvia. While the helper still works after a first sentence, the orb is violet
   and `THINKING` stands there. With the headset off, or with the speaker icon pressed, the
   orb never turns amber.
5. With the voice on, speak. The orb turns light green and its ring follows your voice.
6. While you speak, the last line on the right shows your words in italics, on a fainter blue,
   followed by `…`. When you finish, it becomes your line.
7. With the voice on, press the speaker icon (`Mute voice`) and ask something. The icon turns
   red with a line through it. The answer stands in the whole talk, and you hear nothing. Press the
   red speaker (`Voice off`) to hear Jarvia again.
8. With the voice on, press the microphone icon (`Mute mic`) and speak. The icon turns red with
   a line through it. Nothing appears in the window, and the orb does not follow your voice.
   Type a line: Jarvia answers it. Press the red microphone (`Mic off`) to be heard again.
9. Run `jarvia board set alpha asks "Delete the old copies?"` in a terminal. Within 2 seconds,
   the card `alpha` appears on the left with an amber border, and the question stands on the
   right. Click `yes`. The line `Answer for alpha: yes` goes into the conversation.
10. Open a Claude Code session in a terminal, in some project, and give it a name. Within 10
    seconds its card appears on the left with a grey dot, without a word from you. Close the
    session. Within 10 seconds the card goes away. A card that asks keeps its question.
11. Make the window narrower than 800 pixels. Both columns go away.
12. Press Escape. The window hides, and Jarvia keeps running.
13. Run `jarvia notify "Test notice."` in a terminal. A desktop notification shows the text, and
    the icon turns purple. Open the window: the row `updates` stands on top of `WHAT HAPPENED`,
    with `Test notice.` under it.
14. Run `jarvia thread add "session alpha" notice "alpha is done."` and
    `jarvia thread add mail notice "Two new mails."`. Within 2 seconds, the rows `mail`,
    `session alpha` and `updates` stand on the right, in this order. Click `session alpha`: its
    lines show as a chat, the newest at the bottom, and `alpha is done.` stands as plain text on
    the left under its time. After you talk to alpha, your line stands on a faint blue on the right
    and the answer on the left. Click `back`: the rows come back.
15. Click the card `alpha` on the left. The top bar shows the small orb, `alpha` and
    `Back to Jarvia`, and the conversation of `alpha` fills the middle below it; Jarvia's whole
    talk is gone, and the rows on the right stay. Scroll through the whole conversation, type a
    line and press Enter: it goes to `alpha`. Click another card: the middle changes to that
    session at once. Click `Back to Jarvia`: the top bar says `Jarvia` again, and Jarvia's whole
    talk is back as before.
16. Click the bin right of `session alpha`. The row asks `Delete?` with `yes` and `no`. Click
    `no`: the bin comes back. Click the bin again, then `yes`: the row `session alpha` goes away.
    Restart Jarvia: it stays away, and `jarvia thread list` does not show it.
    Then open a Claude Code session named `alpha` in a terminal, and wait for its card. Run
    `jarvia thread add "session alpha" notice "alpha is done."`. Click the bin right of the name
    on the card `alpha`. The card asks `Stop and delete?`. Click `no`: the card shows as before.
    Click the bin again, then `yes`: the session in the terminal ends, the card `alpha` goes
    away, and so does the row `session alpha`. `claude agents` no longer lists `alpha` as
    running.
17. Run `jarvia run` a second time. It prints `Jarvia is already running.`, and the window of the
    first one opens.
18. Hide the window and run `jarvia show`. The window comes to the front.
19. Choose `Quit` in the menu of the icon. The icon goes away, and `jarvia show` now prints
    `Jarvia is not running. Start it with: jarvia run`.
20. With the voice on, restart the service, or wait for an update, and listen. Jarvia says
    `I am back.` or another wording of it once, and the line stands in the window.
21. In a terminal, run `jarvia chat` and type "what's up?". The answer follows your line. Press
    Ctrl+D to stop.
22. With the voice on, switch the headset off and ask something in the window. The line
    `I cannot speak, so read my answers. …` stands at the foot of `SESSIONS` on the left,
    wrapped to the column, and not above the input line. The note is not in the whole talk.
    Switch the headset on again and ask something: the foot says that the voice is
    back.
23. Take a screenshot to the clipboard, paste it into the input line, type "what do you see?"
    and press Enter. A small preview stands above the input line until Enter, your line reads
    `what do you see? (1 screenshot)`, and Jarvia answers about what the picture shows.
24. Type "remember the word blorptangle". Choose `Quit` in the menu of the icon, and run
    `jarvia run` again. Type "which word did I ask you to remember?". Jarvia answers
    `blorptangle`.
25. Ask Jarvia for an open issue of one of your repositories on GitHub. Its name stands as a
    light blue link in Jarvia's line, easy to read on the plain background. Move the mouse over it: the tooltip shows the address.
    Click it: the issue opens in your browser. With the voice on, listen: Jarvia speaks the name
    and no address.
26. Make the window higher. The orb keeps its size, and the whole talk fills the space between
    the top bar and the input line.
27. Type "first", press Shift+Enter, type "second" and press Enter. Before Enter the field is
    two lines high; after it, one line high again. Both lines go out as one request and stand
    under each other in one block on the faint blue.
28. Ask for something that takes two or three sentences, such as "explain what a tray icon is".
    The answer stands in one block, each sentence on its own line, and not a second time.
29. Open the model menu in the top bar and choose `haiku`. `jarvia settings get brain.model`
    prints `haiku`. Ask something, then hold the mouse over the menu: the tooltip names a Haiku
    model. Ask "what did I say before?": the session is the same.
30. Say or type "think harder". Within two seconds the effort menu shows the next level.
31. Click the card `alpha` of a session that Jarvia opened. The two menus turn grey and show the
    model of `alpha`, or `?`. After `Back to Jarvia`, they show Jarvia's own choice again.

## What it cannot do

- The menus choose the model of Jarvia's own helper, or of a connected session in a Konsole tab,
  not of the router or the tidy step. A change waits while the helper answers.
- A model name that Jarvia cannot use, written by hand in `config.toml`, shows as `Default`.
- After a failed switch, the menu and the file still show the model that failed. Only the
  tooltip and the spoken sentence name the model that really answers. A later change of the
  effort alone tries the failed model again.

- The size of the orb cannot be set.
- The orb does not follow the loudness of Jarvia's own voice; while Jarvia speaks it only
  pulses evenly. A missing headset has no colour or word of its own; the note says it.
- The input line of `jarvia chat` has no Shift+Enter.
- Without a system tray, it has no icon and no notifications, and the window cannot hide.
- A notification shows at most 200 characters.
- `jarvia show` cannot start Jarvia. It only brings a running one to the front.
- It cannot run twice for the same user, not even with another `--config`.
- If an answer takes longer than 10 seconds after `Quit`, a `claude` process can be left
  behind.
- Only the first session that asks shows its question. The answers are only `yes` and `no`; for
  any other answer, type it.
- `WHAT HAPPENED` shows at most 8 rows, and an open thread its last 30 lines. It has no search,
  and you cannot type into a thread or rename it in the window.
- A deleted thread cannot be brought back.
- It cannot stop a session on another machine; it only takes the card and the thread away, and
  the card may come back.
- A stopped session is gone from the list for good; its conversation stays in Claude Code, where
  you can resume it.
- It asks the session to stop and does not force it.
- A thread comes back, empty, when something new happens in its context.
- The whole talk shows its last 200 lines.
- A line in the chat shows no bold and no lists.
- The faint blue behind your lines has no round corners and does not shrink to a short line.
- The opacity of the blue cannot be set.
- A notification, the row of a thread and your own lines show no link: a notification and a row
  show only the name, and your own line shows what you typed.
- `jarvia chat` shows a link as it is written, such as `[issue 42](https://...)`.
- Only `http` and `https` addresses become links, and Jarvia makes no link from a bare number
  such as `#42`.
- While connected, the middle shows none of Jarvia's own talk; only the top bar with the small
  orb and the state word stays.
- The whole talk cannot be hidden, and there is no view with only the last answer.
- The words heard so far show in one colour; the window does not mark which words are still a
  guess.
- It does not show a session that runs on another machine. The helper cannot list those.
- The question and the result on a card come only from the helper.
- A card does not say on which machine the session runs.
- The mute buttons show only with the voice on.
- A mute does not survive a restart.
- The microphone button (`Mute mic`) does not close the microphone. Jarvia still reads it and
  drops what it hears.
- While the microphone is muted, neither your speech nor "stop" cuts the speech off. Use the speaker button
  (`Mute voice`).
- The tray icon does not show a mute, and there is no spoken command and no key for it.
- `I am back.` does not say why Jarvia restarted. Jarvia says nothing when it stops.
- An answer that was under way at a restart is not finished by itself, and the background jobs of
  the helper end with the restart.
- After a restart, the whole talk in the window starts empty, even though the helper remembers
  it.
- `jarvia chat` does not continue the talk of `jarvia run`; it starts anew each time.
- The loudness comes from the microphone frames as they are read. While the hearing model works on
  a long utterance, the ring can stand still for a moment and then catch up.
- `jarvia chat` takes no pictures. The window takes no dropped files, only a pasted picture.
- Jarvia deletes a saved screenshot after 7 days, at the next start.
- The picture goes to Claude as part of the request.
- A connected session on another machine cannot open the file of a picture.
- An open thread shows the path of a picture, not the picture.
