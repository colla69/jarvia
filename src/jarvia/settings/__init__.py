"""The sections of the config file, one module per section.

`jarvia.config` finds each module here whose name does not start with `_`. Such a module holds:

- one frozen dataclass with the settings of the section
- `SECTION`: the name of the section in the config file
- `EXAMPLE`: the section as a new `config.toml` shows it: its header, and for each setting one
  comment line and one line with the default
- `from_table(table)`: checks the keys, applies the defaults and returns the dataclass
"""

# The section that the example config shows first. The others follow in alphabetical order.
FIRST_SECTION = "brain"
