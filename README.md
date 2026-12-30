# Jarvia

"Just a rather very intelligent asshole."

Jarvia is a voice in front of your Claude Code sessions. You talk into a headset, Jarvia
turns your speech into text on your own machine, hands it to a Claude Code session, and
speaks the answer. It also speaks up when a job finishes or needs an answer.

**Status: early.** You can type to a Claude Code session and read its short answers. Jarvia
also prints what the session says by itself, for example when a background job finishes.
Nothing listens or speaks yet. [docs/architecture.md](docs/architecture.md) says what is
being built.

## Try it

You need Python 3.12 or later, and Claude Code installed and signed in.

1. Run `scripts/setup.sh`.
2. Choose the helper session: any project folder in which Claude Code should answer you.
3. Write its path to `~/.config/jarvia/config.toml`. If you set `XDG_CONFIG_HOME`, the
   file is `$XDG_CONFIG_HOME/jarvia/config.toml`.

   ```toml
   [brain]
   folder = "~/path/to/helper-project"   # required
   command = "claude"                    # optional
   extra_args = []                       # optional, more arguments for the command

   [character]                           # optional
   name = "Jarvia"                       # optional, what the voice calls itself
   address = "sir"                       # optional, how it addresses you

   [attention]                           # optional
   names = ["jarvia", "jarvis", "java"]  # optional, speech recognition mishears the name
   window_seconds = 20                   # optional, time for a follow-up without the name

   [conversation]                        # optional
   acknowledge_after_seconds = 2.0       # optional, silence before it says "One moment, sir."
   ```

   [docs/character.md](docs/character.md) describes the character. The voice mode will use
   `[attention]` when it exists; `jarvia chat` answers every line.

4. Run `.venv/bin/jarvia chat`, type a question and press Enter. To stop, press Ctrl+D or
   Ctrl+C.

To use another config file, run `.venv/bin/jarvia chat --config <path>`.

## Develop

You need Python 3.12 or later.

| Task | Command |
|---|---|
| Set up | `scripts/setup.sh` |
| Test | `scripts/test.sh` |
| Lint | `scripts/lint.sh` |

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).
