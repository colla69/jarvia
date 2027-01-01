# Mail

Jarvia reads the mail of one or more accounts over IMAP. It lists the unread mails, finds
mails by their words and reads one mail aloud in short. Reading never marks a mail as read.

Jarvia also answers, writes and sends mail, and files it, when you ask for it. After it sends a
mail, it says in one sentence who got it and what it says. It never deletes a mail for good: the
provider empties the trash.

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

By voice:

1. Say "add my mail account private, you at gmail dot com", with your own name for the account
   and your own address. If the name or the address is missing, Jarvia asks for it.
2. Jarvia opens [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
   in your browser. Sign in with the account that you want to add, create an app password with
   the name `Jarvia`, and tell Jarvia when you see the 16 letters. Google offers app passwords
   only with 2-Step Verification turned on.
3. Jarvia runs `jarvia mail add`, and the window `Jarvia: mail password` opens. Check the address
   in it, paste the 16 letters with their spaces, and select **OK**. You have 100 seconds.
4. Jarvia says the line that the command printed. Never say the password aloud: Jarvia never
   asks for it by voice.

At a terminal:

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

For a second account, repeat the steps with another name, such as `work`. To remove one, say
"remove the work account".

## Another provider

An account at another provider needs the provider's IMAP server, and its SMTP server for
sending. Name them when you add the account, such as
`jarvia mail add work you@example.com --imap-host imap.example.com --smtp-host smtp.example.com`.
Ask the provider for an app password the same way. Jarvia sends over SMTP with TLS on port 465.

The keyring keeps both servers beside the password, and Jarvia hands the password only to
them. An account that you added before Jarvia could send has no SMTP server in the keyring.
It can send through Gmail only. For another provider, remove the account and add it again.

## Answer a mail

Say "answer the first mail and say I will call tomorrow". Jarvia makes a draft, sends exactly
that draft, and says in one sentence who got it and what it says. It reads the draft aloud
before it sends only if you ask for that.

A draft is a file in `mail-drafts/` of the helper folder. Its id comes from its content. A sent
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

Each command changes one mail at most. The helper session may run every command. It runs `add`
and `remove` only when you ask for it. `add` asks for the password in a terminal or in the
window, so only you type it, and the helper session never sees it.

## Try it

1. Start Jarvia and say "add my mail account private, you at gmail dot com". Jarvia opens the
   page of app passwords and waits. Create the password, say that you see it, and paste it into
   the window. Jarvia says `Added the account private (you@gmail.com).` Then say "remove the
   account private", and Jarvia removes it.
2. Create an app password and run `jarvia mail add private you@gmail.com` in a terminal, as
   above. It prints `Added the account private (you@gmail.com).` Run `jarvia mail accounts`. It
   names the account and its address.
3. Run `jarvia mail remove private`, then `jarvia mail add private you@gmail.com < /dev/null`.
   Without a terminal, the window `Jarvia: mail password` opens on top and names the address,
   `imap.gmail.com` and `smtp.gmail.com`. Paste the password with its spaces and select **OK**.
   It prints `Added the account private (you@gmail.com).` Run it once more with another name
   and select **Cancel**: it prints `No password was typed, so nothing changed.`
4. Start Jarvia and ask "any unread mail?". The helper names the unread mails, and they stay
   unread.
5. Say "read me the first one". Jarvia says the mail in short.
6. Say "answer it and say I will call tomorrow". The mail goes out without a question. Jarvia
   says who got it and what it says, and the draft is gone from `mail-drafts/`.
7. Say "archive that mail". The mail leaves the inbox, and Jarvia names it.

## What it cannot do

- It never deletes a mail for good; trashing only moves it.
- It cannot send an attachment.
- It lists at most 20 unread mails for each account, and it searches only the inbox.
- It cannot create the app password for you. Google gives it only to you, signed in.
- Without a terminal on Linux, it needs a desktop (`DISPLAY` or `WAYLAND_DISPLAY`) for the
  password window.
- It does not read a mail aloud before it sends it, unless you ask for that.
- It sends only over SMTP with TLS on port 465.
- It signs in only with an app password, not with your normal password.
