"""The subcommands of `jarvia`, one module per subcommand.

`jarvia.cli` finds each module here whose name does not start with `_`. The module has the name
of its subcommand and holds two functions:

- `register(subcommands)`: adds the parser of the subcommand, with its help text and options
- `run(arguments, dependencies)`: does the work and returns the exit code
"""

EXIT_OK = 0
