"""The installed copy of Jarvia: how it gets a new version, and how it goes back to the old one."""


class UpdateError(Exception):
    """The update did not happen. The message is one line for the owner."""


class BuildFailed(UpdateError):
    """The newest version was fetched, but it cannot be installed or did not pass its self-check.

    Only a version that did not pass its self-check is left out from then on. After any other
    failure, such as one of pip, the next update builds the version again. A failure to fetch
    is a plain `UpdateError`.
    """

    def __init__(self, message: str, name: str) -> None:
        super().__init__(message)
        self.name = name
