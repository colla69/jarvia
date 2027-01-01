# Jarvia

"Just a rather very intelligent asshole." A voice in front of the owner's Claude Code
sessions. The owner talks into a headset; Jarvia turns the speech into text on the same
machine, hands it to a Claude Code helper session, and speaks the short answer. It
speaks up when a job finishes or needs an answer. It is public on GitHub; making money
from it is not a goal.

Jarvia is only the voice: ears, mouth and a bridge to the `claude` command. Jarvia ships
the abilities, such as opening and messaging sessions, as a plugin that it hands to the
helper session. The helper session decides when to use them.
`docs/README.md` names the documents. `docs/architecture.md` holds the design and what is still open. `docs/plan.md` holds the
plan for the helper. `docs/brief.md` is the superseded first brief.

## Stack

- Python 3.12 or later; the version floor is in `pyproject.toml`
- A plain `venv` with `pip`, wrapped by the scripts below. No `uv` or `poetry`.
- `prompt_toolkit` for the chat screen in a terminal
- Qt through `PySide6-Essentials` for the tray icon and the text window of `jarvia run`
- `sounddevice` for the microphone and the speaker
- Silero VAD through `onnxruntime` for the end of speech
- whisper.cpp through `pywhispercpp` for speech to text
- Piper through `piper-tts` for text to speech

## Commands

| Task | Command |
|---|---|
| Set up | `scripts/setup.sh` |
| Test (all) | `scripts/test.sh` |
| Test (one file) | `scripts/test.sh tests/test_cli.py` |
| Lint and format check | `scripts/lint.sh` |
| Lint and format, fixing | `scripts/lint.sh --fix` |

The check is `scripts/lint.sh && scripts/test.sh`; CI runs the same. A long check runs
through the `marketplace-base:test-runner` agent, which runs it on Haiku and reports
only what failed, so the output stays out of the session.

Before each commit, run `scripts/lint.sh --fix`, so that CI finds no format error. A hook in
`.claude/settings.json` formats each Python file after an edit, once `.venv` exists.

## How a change reaches `main`

- `dev` is the working branch. `main` is the release branch, and only the owner merges into it.
- A change to Jarvia's code starts as an issue with the label `agent-ready`. The minion-army
  loop does the rest: a worker opens a pull request into `dev`, a review agent reads it, a fix
  agent corrects it, and the loop merges it. In the owner's own session, write the issue and
  leave the change to the worker.
- The helper writes such an issue too, by voice, with the plugin skill `own-development`.
- After the merge, the issue has the label `on-dev` and stays open until the owner has tried
  the feature and released `dev`. The skill `trial` tries what needs no headset.
- Only the owner merges a change to `.minion/`, `.github/`, `.githooks/`, `.claude/` or
  `LICENSE`. The loop still reviews such a pull request and labels it `needs-owner`.
- The agent `stale-check` compares the feature pages and this setup with the code. Run it
  before a release of `dev`.

## Conventions

- **No test needs hardware.** No microphone, speaker, graphics card or speech model
  download in a test. Use recorded audio under `tests/fixtures/` and fakes.
- **Each speech engine sits behind a small interface.** The rest of the code never
  imports an engine directly.
- **The same code runs on Linux and macOS.** A part that must differ per system goes
  behind one interface with one implementation per system.
- **A new command is a new file** in `src/jarvia/commands/`. It changes no other command
  and not `cli.py`.
- **A new settings section is a new file** in `src/jarvia/settings/`. It changes no other
  section and not `config.py`.
- **Plain, well-named Python.** The owner does not read Python daily. Prefer a longer
  clear name and a simple function to a clever construct.
- **A change that the owner can notice updates its feature page** in `docs/features/`, in
  the same pull request: the text, `## Try it` and `## What it cannot do`. A new feature
  gets a new page and a row in `docs/features/README.md`.
- **The README is the visit card.** It stays under 100 lines and links to the feature pages. A
  detail goes into its feature page, never into the README.
- **A change that makes this setup wrong corrects it** in the same pull request. The setup is
  this file, the skills in `.claude/skills/` and the agents in `.claude/agents/`. A new
  dependency, command, script, branch rule or label is such a change.
- **Start the unmodified `claude` command.** Never read, store or pass on a Claude
  login or token.

## Boundaries

- No keys, passwords or tokens in the repository, ever. Git history keeps them.
- No real project names, transcripts, recordings, machine names or addresses in the
  repository. It is public.
- No audio leaves the machine. Speech to text and text to speech run locally.
- Jarvia opens no network port.
- Jarvia picks the sound devices for its own stream only. Never change the system's default
  microphone or output, the mode of a device or the stream of another program, neither in the
  code nor by hand to make a trial work.
- GitHub never reaches into a machine: no self-hosted runner, no webhook, no deployment that
  GitHub starts. Jarvia fetches its own updates from the public repository, by the owner's
  decision; see `[update]`.
- Never open the same Claude Code session in two places. Work on a fork of it.
- The helper asks for no yes. The guard refuses only the never-list in `docs/features/guard.md`.
  Only the owner adds a rule to that list.
