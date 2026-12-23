"""The two kinds of failure a tool can report."""


class ToolError(Exception):
    """The request was wrong or refused (bad SQL, bad arguments)."""


class PlatformUnavailable(Exception):
    """A platform system could not be read (database down, log file missing)."""
