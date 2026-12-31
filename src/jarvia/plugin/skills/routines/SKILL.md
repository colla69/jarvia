---
name: routines
description: Runs, names and writes the owner's routines, which are named lists of steps. Use when the owner says the name of a routine, asks which routines exist, or wants a new one.
---

# Routines

A routine is a file `routines/<name>.md` in the helper folder, which is your working folder. Its first line is the name that the owner says. The other lines are the steps. `routines/README.md` explains the format and is not a routine.

To see which files exist, run:

```bash
ls routines
```

If the folder does not exist, there are no routines yet.

## When the owner names a routine

1. Find the file whose first line fits the name. If no file fits, or if several fit, say which routines exist and ask. Then stop.
2. Read the file.
3. Do the steps in their order. The guard checks each step as it checks everything else you do.
4. If the guard asks for a yes, say what the step will do and wait. After the yes, do the step again, unchanged, and go on.
5. If the guard never allows a step, stop and say which step it refused. Do not look for another way to do it.

## When the owner asks which routines exist

Read the first line of each file, and say these names in one sentence.

## When the owner wants a new routine

1. If the name or the steps are not clear, ask. Then stop.
2. If a routine with that name exists, say so and ask whether to replace it. Then stop.
3. Write the file with the `Write` tool and its full path. Use lowercase letters and hyphens in the file name. Put the name on the first line and one step on each further line.
4. Get the date for the logbook:

   ```bash
   date +%F
   ```

5. Add one line to `logbook.md`: the date, the new routine, and why the owner wants it.
6. Read the steps back to the owner.
