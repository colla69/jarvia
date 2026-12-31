"""The installed copy of Jarvia: how it gets a new version, and how it goes back to the old one."""


class UpdateError(Exception):
    """The update did not happen. The message is one line for the owner."""
