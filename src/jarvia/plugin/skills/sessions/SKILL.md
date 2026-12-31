---
name: sessions
description: Names the running Claude Code sessions and sends them messages. Use when the owner asks what is running or which sessions exist, wants to tell or ask a session something, or wants to open or stop a session.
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

## When the owner wants to open or stop a session

Say that you cannot do that yet. Do not look for another way to do it.
