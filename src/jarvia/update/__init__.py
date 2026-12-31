"""The installed copy of Jarvia: how it gets a new version, and how it goes back to the old one."""


class UpdateError(Exception):
    """The update did not happen. The message is one line for the owner."""


class BuildFailed(UpdateError):
    """The newest version was built just now, and it did not pass its self-check.

    A failure on the way, such as pip without a network, is a plain `UpdateError`.
    """

    def __init__(self, message: str, name: str) -> None:
        super().__init__(message)
        self.name = name
