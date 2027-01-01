# The update

Jarvia can keep an installed copy of itself, apart from the folder where you work on it. That
copy updates itself from the public repository, and it goes back to the version before when a
new one does not start.

## The installed copy

Run `jarvia update install` once. It builds the newest version into `install/` in the helper
folder. If Jarvia starts at login, the service starts the installed copy from then on. If not,
run `jarvia service install` afterwards; see [start at login](service.md).

The guard refuses none of these commands. It refuses only a change in `install/` by the helper.

| Command | What it does |
|---|---|
| `jarvia update install` | Installs the newest version and lets the service at login start it |
| `jarvia update now` | Gets the newest version, switches to it and restarts the service |
| `jarvia update status` | Says which version runs, and which newer one is known |

The copy follows the branch `dev` of `https://github.com/colla69/jarvia.git`. Every change arrives
there first, so you get new things early, and now and then something is broken. An update
downloads code from the public repository and runs it on your machine with your rights. To follow another
branch or your own fork, set `branch` or `repository` under `[update]`. Only you can change
`[update]`; `jarvia settings set` refuses it. Do not change anything in `install/`. To remove the
copy, run `jarvia service uninstall` first and then delete `install/`.

## The update by itself

While the installed copy runs as the service, it builds the newest version every
`check_every_minutes`. When one is ready, it waits until you have said or typed nothing for a
minute and no answer is under way, but no longer than 30 minutes. Then it says "Updating myself.
Back in a moment." or another wording of it, restarts, and the new version tells you what
changed. After the restart it first says "I am back." or another wording of it, and the line
`Updated: ...` follows it. If the new version
cannot be installed or fails its self-check, Jarvia tells you once and stays on the old one.
Without a network, it stays quiet and tries again in the next round.

```toml
[update]
automatic = true             # false: update only with `jarvia update now`
check_every_minutes = 15     # 5 or more
```

## Going back

A new version must pass a self-check before Jarvia switches to it. If it then starts twice
without showing its tray icon or its window, the next start goes back to the version before, and
Jarvia tells you. On macOS, that next start can be your next login, because macOS starts Jarvia
again only after a crash.

## Try it

1. Run `jarvia update install`. It prints `Installed Jarvia <version> in ...`.
2. Run `jarvia service install`, if Jarvia does not start at login yet.
3. Run `jarvia update status`. It names the version that runs.
4. Run `jarvia update now`. With no new commit on `dev`, it prints `Already up to date.`
5. With the installed copy running as the service, wait for a new commit on `dev`. Then leave
   Jarvia alone. Within `check_every_minutes`, 15 by default, and a quiet minute, it says
   "Updating myself. Back in a moment." or another wording of it, and after the restart it names
   the changes.
6. Say "update yourself". The helper runs `jarvia update now` without a question.

## What it cannot do

- It has no command to go back to an older version by hand.
- It updates itself only while the installed copy runs as the service. `jarvia chat`, a Jarvia
  from a working folder and a copy that you started by hand never do.
- It cannot look for a new version more often than every 5 minutes.
- After 30 minutes of waiting for a quiet minute, it updates even while you talk to it.
- `jarvia update now` and `status` work only after `jarvia update install`.
- It checks that a new version starts, not that it does everything right.
