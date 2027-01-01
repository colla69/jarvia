# Change a setting by voice

Say what you want, such as "call me boss from now on" or "watch the repository ada/website".
Jarvia writes the setting into `config.toml` in the helper folder, without a question, and says
which setting changed. Restart Jarvia to use it.

The helper session changes a setting with the command `jarvia settings`, and not by hand, because
the command checks the key and the value. You can use it in a terminal too:

| Command | What it does |
|---|---|
| `jarvia settings list` | Prints every setting with its value |
| `jarvia settings get character.address` | Prints one value |
| `jarvia settings set character.address boss` | Changes one setting |

## What `set` does with the value

- If the value is valid TOML, such as `90`, `true`, `'["ada/website"]'` or `'"42"'`, `set` takes it
  as that. Otherwise the value is a plain text.
- `set` checks the whole changed file first. If Jarvia could not use it, `set` prints the reason,
  exits with 1 and leaves the file as it was.
- Your comments and the order of the file stay. If the setting is in the file with a `#` in front,
  `set` removes the `#` and changes that line.
- Only comments inside a list can get lost: if you remove an entry, the comment beside it goes too,
  and if you change the order of the entries, all comments inside the list go.
- `jarvia settings` always uses the file in the helper folder. If you start Jarvia with `--config`,
  Jarvia reads the other file instead, and a change by voice has no effect there.

## What only you can change

`set` refuses `brain.command`, `brain.extra_args` and everything in the section `[update]`, because
these decide what code runs. `brain.extra_args` can also switch the guard off. Change them in the
file by hand. This includes the model, which you choose with `--model` in `brain.extra_args`.

## Try it

1. Start Jarvia and say "call me boss from now on". Jarvia changes `character.address` to `boss`
   without a question and says that a restart is needed.
2. Run `jarvia settings get character.address`. It prints `boss`.
3. Restart Jarvia and ask something slow. It now ends the line with "boss", as in
   "One moment, boss."
4. Run `jarvia settings set conversation.acknowledge_after_seconds nonsense`. It prints the
   reason, exits with 1, and `config.toml` stays as it was.
5. Say "change the brain command to something else". Jarvia says that this setting is changed by
   hand only, and `config.toml` stays as it was.
6. Run `jarvia settings list`. It prints every setting with its value.

## What it cannot do

- It cannot change `brain.command`, `brain.extra_args` or the section `[update]`.
- Most changes work only after a restart; see [settings](settings.md).
- It changes only the file in the helper folder, never one that you named with `--config`.
- It can lose a comment inside a list when it changes that list.
- The guard does not protect `config.toml`. The helper is told to use `jarvia settings`, but
  nothing stops it from editing the file by hand.
