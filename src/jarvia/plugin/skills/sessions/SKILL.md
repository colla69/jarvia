---
name: sessions
description: Names the running Claude Code sessions, sends them messages, and opens and stops sessions in the owner's projects. Use when the owner asks what is running or which sessions exist, wants to tell or ask a session something, or wants to open or stop a session, or wants to be connected to a session or go back, or wants another model or effort "here" or for a named session. Also use for each line that starts with `[to session NAME]`. Also use for a message from a session whose first line starts with `The owner types to you from the session`. Also use when Jarvia asks to refresh the board.
---

# Sessions

Jarvia keeps a board of the sessions. Keep it current with `jarvia board`, as the steps below say. Put each session name in quotes. The command prints nothing when it works. If it prints an error, go on with the step and do not mention the board.

After each call of the `ListAgents` tool, run this command with the names of all sessions that it listed:

```bash
jarvia board seen "NAME1" "NAME2"
```

Jarvia itself adds and removes the sessions of this machine. `jarvia board seen` does not remove them, so also list the sessions of other machines that `ListAgents` shows.

## When Jarvia asks to refresh the board

Jarvia sends `Refresh the board: call ListAgents and run jarvia board seen. Answer with the one word done.` right after the start and then every few minutes. The owner does not hear your answer.

1. Call the `ListAgents` tool, and run `jarvia board seen` with all session names.
2. Answer with the one word `done`. Do nothing else: send no message, and change no card in another way.

## When the owner asks what is running

1. Call the `ListAgents` tool, and run `jarvia board seen` with all session names.
2. Name the sessions in one sentence. If there are none, say so.

## When the owner wants to tell or ask a session something

1. Call the `ListAgents` tool, run `jarvia board seen` with all session names, and find the session by the name that the owner said.
2. If no name fits, or if several names fit, say which sessions exist and ask which one the owner means. Then stop. Never guess a session.
3. Send the message to that session with the `SendMessage` tool. If the tool offers to notify you when the session goes idle, ask for it.
4. If the tool reports an error, say that the message was not sent, and why. Then stop.
5. If the owner expects a reply, because the message is a question or a job whose result the owner wants, run this command with the session's name in place of NAME:

   ```bash
   jarvia wait start NAME
   ```

6. If the message is a job or a question, run `jarvia board set "NAME" working`, with the session's name in place of NAME.
7. Say that the message is sent.

## When a message from a session starts with `The owner types to you from the session NAME instead of speaking.`

The owner sits at the session NAME and types to you there. The message holds the owner's line in quotes, after `The owner's line is:`.

1. Do not run `jarvia wait end`, and do not change the board for this message. It is not a reply.
2. Do what the line in quotes asks, as you would for a line that the owner speaks.
3. Send your answer to the session NAME with the `SendMessage` tool. Write it as you would say it, in one or two sentences.
4. End your turn with this line, and write nothing after it, so that Jarvia says nothing aloud:

   [not for speech]

## When a reply from a session arrives

1. Run `jarvia wait end NAME`, with the session's name in place of NAME.
2. Run `jarvia board set "NAME" done "the result in one sentence"`, with the session's name in place of NAME and the result of the reply in one sentence.
   Also run `jarvia thread add "session NAME" notice "the result in one sentence"`, with the same name and sentence.
3. Call the `ListAgents` tool, and run `jarvia board seen` with all session names.
4. Say the reply in one or two sentences.

## When Claude Code reports that a session held or refused the message, waits for an approval, went idle or ended without a reply

1. Say so at once, in one sentence.
2. If the session waits for an approval, the wait goes on. Otherwise run `jarvia wait end NAME`, with the session's name in place of NAME.
3. If the session waits for an approval or asks the owner something, run `jarvia board set "NAME" asks "the question in one sentence"`, with the session's name in place of NAME and its question in one sentence.
   Also run `jarvia thread add "session NAME" notice "the question in one sentence"`, with the same name and sentence.
4. If the session ended, run `jarvia board remove "NAME"`, with the session's name in place of NAME.

Report only what Claude Code tells you. Do not look into another session to find out its state.

## When the owner wants to be connected to a session, or to go back to you

1. To connect, run `jarvia connect "NAME"`, with the name that the owner said in place of NAME. To go back, run `jarvia connect back`.
2. Say nothing more than the line that the command prints, if it prints one. Jarvia itself tells the owner that the connection changed.

## When a request starts with `[to session NAME]`, or its line after `[now]` does

The owner is connected to that session, and the rest of that line is for it. Lines of a thread can come first, from `[thread: ...]` up to `[now]`; they are context for you, and they are never sent.

1. If the text asks for another model or effort, such as "use sonnet here", follow the section "When the owner wants another model or effort" instead, and stop. Otherwise send only the text after `[to session NAME]` to that session with the `SendMessage` tool, unchanged and without a word of your own.
2. Run `jarvia board set "NAME" working` and `jarvia wait start "NAME"`, with the session's name in place of NAME.
3. When the reply arrives, run `jarvia wait end "NAME"` and `jarvia board set "NAME" done`.
4. Say the reply as the session wrote it, in sentences that can be spoken. Leave out code and tables, and say in a few words that you left them out. Add no remark of your own.
5. If the session cannot be reached, say so in one sentence, and run `jarvia connect back`.

## When the owner answers the question whether to keep waiting

Jarvia asks this question itself, such as "No answer from alpha after 15 minutes. Shall I keep waiting?". You do not see the question in the conversation.

1. If the owner gives a short answer, such as "yes" or "no", that fits nothing you said, read the last lines of `notices.log` in the helper folder. Find the last line that asks whether to keep waiting, and take the session's name from it. If there is no such line, ask the owner what the answer is about.
2. If the owner says yes, run `jarvia wait start NAME` again, with the session's name in place of NAME.
3. If the owner says anything else, run `jarvia wait end NAME`, and say that you stopped waiting.

## When the owner wants to open a session in a project

1. Run this command, with the project name that the owner said in place of NAME:

   ```bash
   jarvia session open NAME
   ```

   If the owner names a model, such as "open a session in alpha with sonnet", add `--model MODEL`, with `opus`, `sonnet`, `haiku`, `fable` or the full model name in place of MODEL. If the owner names an effort, such as "and think hard", add `--effort EFFORT`, with one of `low`, `medium`, `high` and `xhigh` in place of EFFORT. A session that Jarvia opens cannot get `max`.

2. Say the line that the command prints. If it names several projects, ask which one the owner means. Never guess a project.
3. Call the `ListAgents` tool, and run `jarvia board seen` with all session names.

## When the owner wants another model or effort, such as "use sonnet here" or "think harder here"

1. Find the session that the owner means:
   - If the owner names a session, it is that session.
   - If the owner names none, and the line starts with `[to session NAME]`, or its line after `[now]` does, it is the connected session NAME. Do not send this line to the session.
   - Otherwise the owner means you. Follow the skill `setup`, and stop.
2. If `jarvia session list` names the session, Jarvia opened it, and it has no terminal. Say in one sentence that Jarvia cannot change its model or effort, and that the owner changes it in the model menu of the Claude app. Change nothing, and stop.
3. Otherwise run these commands once, with the session's name in place of NAME:

   ```bash
   jarvia screen start
   jarvia session model "NAME"
   ```

   For a model, add `--model MODEL`, with `opus`, `sonnet`, `haiku`, `fable` or the full model name in place of MODEL. For an effort, add `--effort EFFORT`, with one of `low`, `medium`, `high`, `xhigh` and `max`. For "think harder", take the next level above the one that the owner named before, or `high` if you do not know it. For both, add both.
4. Say the line that the command prints, and nothing more. If it says that it typed nothing, do not try another way: do not send `/model` as a message, and do not use the skills `screen` or `apps` for it. Change nothing of your own instead.

## When the owner asks which sessions Jarvia opened

1. Run this command:

   ```bash
   jarvia session list
   ```

2. Say the line that it prints.

## When the owner wants to stop a session

You can only stop a session that Jarvia opened. Sessions that Jarvia did not open are only named and messaged, never stopped.

1. Run `jarvia session list` and find the session by the name that the owner said. If it is not in the list, say so, and stop.
2. Run this command, with the session name in place of NAME:

   ```bash
   jarvia session stop NAME
   ```

3. Say the line that it prints.
4. Call the `ListAgents` tool, and run `jarvia board seen` with all session names.

Do not look for another way to open or stop a session.
