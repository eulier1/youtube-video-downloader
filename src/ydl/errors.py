"""Exit-code errors for the CLI."""


class UserError(Exception):
    """The request or configuration is invalid. Exit 1."""


class SecurityError(UserError):
    """A safety check failed. Exit 1."""


class DependencyError(Exception):
    """A required program or library is missing. Exit 2."""


class DownloadError(Exception):
    """Extraction or download failed. Exit 3."""


class PartialDownloadError(Exception):
    """At least one playlist item failed and at least one succeeded. Exit 4."""

    def __init__(
        self,
        message: str,
        *,
        outputs: tuple[str, ...],
        succeeded: int,
        failed: int,
    ) -> None:
        super().__init__(message)
        self.outputs = outputs
        self.succeeded = succeeded
        self.failed = failed
