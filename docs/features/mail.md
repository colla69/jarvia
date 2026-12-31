# Mail

Jarvia reads the mail of one or more accounts over IMAP. It lists the unread mails, finds
mails by their words and reads one mail aloud in short. It never marks a mail as read, and it
does not write, send or delete mail.

Each account has a name, such as `private` or `work`. That is the word you say for it.

## The password

Jarvia signs in with an app password of the mail provider, not with your normal password. You
type it once in a terminal. Jarvia keeps it only in the keyring of the system: the Keychain on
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
   and your own address. When it asks for the password, type the 16 letters without the spaces.

Jarvia signs in once to check the password. Then it stores the password in the keyring and
writes the account into `config.toml` in the helper folder:

```toml
[mail.accounts.private]
address = "you@gmail.com"
```

For a second account, repeat the steps with another name, such as `work`.

## Another provider

An account at another provider needs the provider's IMAP server. Name it when you add the
account, such as `jarvia mail add work you@example.com --imap-host imap.example.com`. Ask the
provider for an app password the same way.

## The commands

| Command | What it does |
|---|---|
| `jarvia mail add <name> <address> [--imap-host <host>]` | Adds an account. Only in a terminal. |
| `jarvia mail remove <name>` | Removes the account and its password. |
| `jarvia mail accounts` | Names the accounts and their addresses. |
| `jarvia mail unread [--account <name>]` | Lists the unread mails of the inbox, at most 20 per account. |
| `jarvia mail search <words> [--account <name>]` | Lists the mails of the inbox with these words. |
| `jarvia mail read <id>` | Shows one mail, such as `private-4821`. |

The helper session may run every command but `add` and `remove`. The guard refuses those two for
it.
