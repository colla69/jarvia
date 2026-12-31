"""The sections of the config file, one module per section.

`jarvia.config` finds each module here whose name does not start with `_`. Such a module holds:

- one frozen dataclass with the settings of the section
- `SECTION`: the name of the section in the config file
- `EXAMPLE`: the lines that the example config shows for the section, or an empty text
- `from_table(table)`: checks the keys, applies the defaults and returns the dataclass
"""

# The section that the example config shows first. The others follow in alphabetical order.
FIRST_SECTION = "brain"
