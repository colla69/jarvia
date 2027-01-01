# Start at login

Jarvia can start by itself each time you log in to the desktop, as a service of your user. It
needs no `sudo`.

## The commands

If Jarvia runs already, choose `Quit` in the menu of its tray icon first. Then run
`jarvia service install`. Jarvia starts at once, and at each login from then on.

| Command | What it does |
|---|---|
| `jarvia service install` | Starts Jarvia now and at each login |
| `jarvia service status` | Says whether Jarvia starts at login, and whether the service is running |
| `jarvia service uninstall` | Stops Jarvia and no longer starts it at login |

If you have an [installed copy](update.md), the service starts that copy. If not, it starts the
Jarvia from which you ran `jarvia service install`.

## After a crash and after `Quit`

After a crash, Jarvia starts again by itself. After `Quit`, it stays off until the next login. On
Linux, a wrong `config.toml` does not make it start again and again: Jarvia shows the error once,
and stays off until you correct the file.

The sessions that Jarvia opened run on when the service stops.

## `PATH` and `JARVIA_HOME`

The service keeps the `PATH` and the `JARVIA_HOME` of the terminal where you ran
`jarvia service install`. It needs the `PATH` to find `claude` and `gh`, and `JARVIA_HOME` to
find your helper folder. If you moved Jarvia, or changed your `PATH` or `JARVIA_HOME`, run
`jarvia service install` again. If `JARVIA_HOME` names no usable folder, `jarvia service install`
says why and installs nothing.

## The file on each system

- **Linux:** the command writes `~/.config/systemd/user/jarvia.service`. It works on a desktop
  that starts `graphical-session.target` of systemd. To read the log, run
  `journalctl --user -u jarvia`.
- **macOS:** the command writes `~/Library/LaunchAgents/io.github.jarvia.plist`.

## Try it

1. If Jarvia runs, choose `Quit` in the menu of its tray icon.
2. Run `jarvia service install`. The tray icon appears within a few seconds.
3. Run `jarvia service status`. It says that Jarvia starts at login and that the service runs.
4. Log out and log in again. The tray icon appears without a command from you.
5. Choose `Quit`. The icon goes away and does not come back until the next login.
6. Run `jarvia service uninstall`. `jarvia service status` now says that Jarvia does not start
   at login, and the file of your system is gone.

## What it cannot do

- It works only on Linux with systemd and on macOS.
- On Linux, it needs a desktop that starts `graphical-session.target`.
- It does not notice a new `PATH` or `JARVIA_HOME`. Run `jarvia service install` again.
- On macOS, it starts Jarvia again only after a crash.
- A Jarvia that you start by hand does not run beside the service, because only one Jarvia runs
  for each user. Choose `Quit` first.
