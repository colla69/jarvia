# Its own development

You talk to Jarvia about Jarvia itself. Say "you should be able to do X" or "that is a bug in
you", and Jarvia reads its own code, writes the issue for the workers of its repository, and
says the number of the issue. Ask "how is that issue going?", and it says where the issue
stands, for example that it is on `dev` and comes with the next update.

Jarvia never changes its own code in place. It reads the installed copy in `install/current`
and changes nothing there. A change to Jarvia starts as an issue with the label `agent-ready`,
and the workers of the repository build it.

The skill `own-development` in the plugin does this. It uses `gh` for GitHub and
`jarvia settings` for the watch.

Each issue follows one form: a Conventional Commits title, then `## What happens today` or
`## Goal`, `## What changes`, `## Tests`, `## Done when` and `## Not part of this issue`. The
repository is public, so an issue holds no name of a machine, a user, a project or a person, no
path of the home folder, no address or mail text, no line of a log or a transcript, and no key,
password or token.

After it writes an issue, Jarvia adds the repository and the labels `on-dev` and `needs-input`
to `[watch]`, if they are missing, so that it says unasked when the issue moves. The watch
starts with the next start of Jarvia.

You need:

- an installed copy, which `jarvia update install` makes
- `gh`, signed in with `gh auth login`, with the right to write issues in the repository that
  `update.repository` names

## Try it

1. Say "how do you decide when I have stopped speaking?". You hear a short answer from the code.
2. Say "you should say the time when I ask for it". You hear what the issue will ask for, and
   then its number.
3. Open the issue on GitHub. It has the form above, the label `agent-ready` and nothing private.
4. Say "how is that issue going?". You hear its state in one sentence.

## What it cannot do

- It does not change its own code in place.
- It writes no issue in a repository in which you may not write. Without the right to set
  labels, it writes the issue without them, and the maintainer of the repository decides.
- It does not answer a question of the loop for you. For `needs-input`, it reads the question
  to you, and you answer it on GitHub.
- It cannot try a change that needs your ears or your voice.
- Until the guard drops its yes (#107), the guard asks before each issue that Jarvia writes and
  refuses a read in `install/`.
