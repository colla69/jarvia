---
name: sessions
description: Names the running Claude Code sessions, sends them messages, and opens and stops sessions in the owner's projects. Use when the owner asks what is running or which sessions exist, wants to tell or ask a session something, or wants to open or stop a session.
---

# Sessions

## When the owner asks what is running

1. Call the `ListAgents` tool.
2. Name the sessions in one sentence. If there are none, say so.

## When the owner wants to tell or ask a session something

1. Call the `ListAgents` tool and find the session by the name that the owner said.
2. If no name fits, or if several names fit, say which sessions exist and ask which one the owner means. Then stop. Never guess a session.
3. Send the message to that session with the `SendMessage` tool.
4. If the tool reports an error, say that the message was not sent, and why. Otherwise say that it is sent.

## When the owner wants to open a session in a project

1. Run this command, with the project name that the owner said in place of NAME:

   ```bash
   jarvia session open NAME
   ```

2. Say the line that the command prints. If it names several projects, ask which one the owner means. Never guess a project.

## When the owner asks which sessions Jarvia opened

1. Run this command:

   ```bash
   jarvia session list
   ```

2. Say the line that it prints.

## When the owner wants to stop a session

You can only stop a session that Jarvia opened. Sessions that Jarvia did not open are only named and messaged, never stopped.

1. Run `jarvia session list` and find the session by the name that the owner said. If it is not in the list, say so, and stop.
2. Run this command, with the session name in place of NAME. Do not ask first, because the guard stops the command the first time and tells you to ask:

   ```bash
   jarvia session stop NAME
   ```

3. When the guard asks for a yes, say which session you will stop, and ask the owner to say yes. Stop here until the owner answers. Anything but a yes means no.
4. After the yes, run the same command again, unchanged. Say the line that it prints.

Do not look for another way to open or stop a session.
