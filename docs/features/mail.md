# Mail

Jarvia reads the mail of one or more accounts over IMAP. It lists the unread mails, finds
mails by their words and reads one mail aloud in short. Reading never marks a mail as read.

Jarvia also answers and writes mail, and files it. It reads each mail aloud before it sends
it, and it sends only after your yes. It archives a mail or moves it to the trash only after
your yes too. It never deletes a mail for good: the provider empties the trash.

Each account has a name, such as `private` or `work`. That is the word you say for it.

## The password

Jarvia signs in with an app password of the mail provider, not with your normal password. You
paste it once: at a terminal, or into a small window of Jarvia when `jarvia mail add` runs
without a terminal. The window is titled `Jarvia: mail password`, names the address and both
servers, hides the letters, and closes by itself after 100 seconds. Jarvia keeps it only in the keyring of the system: the Keychain on
macOS, or KDE Wallet or another Secret Service on Linux. It is never in a file, a setting or an
output, and the helper session never sees it.

## Create an app password at Google

Google's own help page is [Sign in with app passwords](https://support.google.com/accounts/answer/185833).

1. Turn on 2-Step Verification for the Google account, at
   [myaccount.google.com/security](https://myaccount.google.com/security). Google offers app
   passwords only with it.
2. Open [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) and sign in.
3. Type a name for the app password, such as `Jarvia`, and select **Create**.
4. Google shows a password of 16 letters. Keep the page open. Google never shows it again.
5. In a terminal, run `jarvia mail add private you@gmail.com`, with your own name for the account
   and your own address. When it asks for the password, paste the 16 letters. For a Gmail
   address, Jarvia removes the spaces between the four groups.

Jarvia signs in once to check the password. Then it stores the password in the keyring and
writes the account into `config.toml` in the helper folder:

```toml
[mail.accounts.private]
address = "you@gmail.com"
```

For a second account, repeat the steps with another name, such as `work`.

## Another provider

An account at another provider needs the provider's IMAP server, and its SMTP server for
sending. Name them when you add the account, such as
`jarvia mail add work you@example.com --imap-host imap.example.com --smtp-host smtp.example.com`.
Ask the provider for an app password the same way. Jarvia sends over SMTP with TLS on port 465.

The keyring keeps both servers beside the password, and Jarvia hands the password only to
them. An account that you added before Jarvia could send has no SMTP server in the keyring.
It can send through Gmail only. For another provider, remove the account and add it again.

## Answer a mail

Say "answer the first mail and say I will call tomorrow". Jarvia makes a draft, reads you the
recipient, the subject and the whole text, and asks for a yes. After the yes it sends exactly
that draft. If you want a change, it makes a new draft and reads it again.

A draft is a file in `mail-drafts/` of the helper folder. Its id comes from its content, so a
draft that changes after you heard it gets a new id, and the yes no longer fits it. A sent
draft is removed, so it cannot go out twice.

Gmail keeps a copy of each sent mail in its sent folder by itself. For another provider,
Jarvia puts the copy there.

## The commands

| Command | What it does |
|---|---|
| `jarvia mail add <name> <address> [--imap-host <host>]` | Adds an account. Asks for the password at a terminal, or else in a window on the desktop. |
| `jarvia mail remove <name>` | Removes the account and its password. |
| `jarvia mail accounts` | Names the accounts and their addresses. |
| `jarvia mail unread [--account <name>]` | Lists the unread mails of the inbox, at most 20 per account. |
| `jarvia mail search <words> [--account <name>]` | Lists the mails of the inbox with these words. |
| `jarvia mail read <id>` | Shows one mail, such as `private-4821`. |
| `jarvia mail draft --to <address> --subject <text> --body <text> [--account <name>]` | Stores a draft of a new mail and prints it. Sends nothing. |
| `jarvia mail draft --reply-to <id> --body <text>` | Stores a draft of an answer to the sender, in the same thread. |
| `jarvia mail send <draft id>` | Sends the draft, unchanged, and removes it. |
| `jarvia mail archive <id>` | Moves one mail out of the inbox into the archive. |
| `jarvia mail trash <id>` | Moves one mail to the trash. |
| `jarvia mail mark-read <id>`, `jarvia mail mark-unread <id>` | Marks one mail. |

Each command changes one mail at most. The helper session may run every command but `add` and
`remove`. The guard refuses those two for it. For `send`, `archive` and `trash`, the guard waits
for your yes, and one yes allows one unchanged call.

## Try it

1. Create an app password and run `jarvia mail add private you@gmail.com`, as above. It prints
   `Added the account private (you@gmail.com).`
2. Run `jarvia mail accounts`. It names the account and its address.
3. Run `jarvia mail remove private`, then `jarvia mail add private you@gmail.com < /dev/null`.
   Without a terminal, the window `Jarvia: mail password` opens on top and names the address,
   `imap.gmail.com` and `smtp.gmail.com`. Paste the password with its spaces and select **OK**.
   It prints `Added the account private (you@gmail.com).` Run it once more with another name
   and select **Cancel**: it prints `No password was typed, so nothing changed.`
4. Start Jarvia and ask "any unread mail?". The helper names the unread mails, and they stay
   unread.
5. Say "read me the first one". Jarvia says the mail in short.
6. Say "answer it and say I will call tomorrow". Jarvia reads the recipient, the subject and the
   text, and asks for a yes. Say "no". Nothing is sent.
7. Ask again and say "yes". The mail goes out, and the draft is gone from `mail-drafts/`.
8. Say "archive that mail". Jarvia asks for a yes, and after it, the mail leaves the inbox.

## What it cannot do

- It never deletes a mail for good; trashing only moves it.
- It cannot send an attachment.
- It lists at most 20 unread mails for each account, and it searches only the inbox.
- It cannot add or remove an account by voice yet. You run `jarvia mail add` yourself.
- It cannot create the app password for you. Google gives it only to you, signed in.
- Without a terminal on Linux, it needs a desktop (`DISPLAY` or `WAYLAND_DISPLAY`) for the
  password window.
- It sends only over SMTP with TLS on port 465.
- It signs in only with an app password, not with your normal password.
