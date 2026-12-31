#!/bin/sh
# Starts the installed Jarvia, and goes back to the version before when a new one does not start.
# `jarvia update install` writes this file. It belongs to no version, so a broken version cannot
# break it.

data_folder=$(cd "$(dirname "$0")" && pwd -P) || exit 1
current=$(cd "$data_folder/current" 2>/dev/null && pwd -P)
previous=$(cd "$data_folder/previous" 2>/dev/null && pwd -P)

starts=0
if [ -f "$current/starts" ]; then
    starts=$(wc -l < "$current/starts")
fi

# A version writes `healthy` when its tray icon or its window is up.
if [ "$starts" -ge 2 ] && [ ! -e "$current/healthy" ] &&
    [ -n "$previous" ] && [ "$previous" != "$current" ]; then
    basename "$current" > "$data_folder/rolled-back"
    # -n: replace the link itself, and do not write into the folder that it points to.
    ln -sfn "versions/$(basename "$previous")" "$data_folder/current"
    current=$previous
fi

if [ -n "$current" ]; then
    date >> "$current/starts"
fi
exec "$data_folder/current/venv/bin/jarvia" run
