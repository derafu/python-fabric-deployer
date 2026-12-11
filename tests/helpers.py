"""Helpers shared by the tests."""
from invoke.context import Context
from invoke.exceptions import UnexpectedExit
from invoke.runners import Result


class LocalRunner(Context):

    """
    Local runner for tests: runs the real commands in a local shell.

    Output is hidden and no pseudo-terminal or stdin is used, so the
    commands run the same way under pytest (no terminal) as on a server.
    """

    def run(self, command: str, **kwargs: object) -> Result | None:
        """
        Run a command locally, quietly and without a terminal.

        :param command: Shell command.
        :type command: str

        :param kwargs: Runner options; ``warn`` is kept, the output
            options are overridden.
        :type kwargs: dict

        :return: Result of the command.
        :rtype: Result or None
        """
        return super().run(
            command,
            warn=bool(kwargs.get("warn", False)),
            hide=True,
            pty=False,
            in_stream=False,
        )


class RecordingRunner(Context):

    """
    Fake runner: records the commands instead of running them.

    Every command succeeds with no output, except those that end with
    ``fail_suffix``: they exit with code 1 and, like invoke, raise
    ``UnexpectedExit`` unless ``warn`` is set.
    """

    def __init__(self, fail_suffix: str | None = None) -> None:
        """
        Initialize the runner.

        :param fail_suffix: Commands ending with it fail.
        :type fail_suffix: str or None
        """
        super().__init__()
        self.fail_suffix = fail_suffix
        self.commands: list[str] = []
        self.options: list[dict[str, object]] = []

    def run(self, command: str, **kwargs: object) -> Result | None:
        """
        Record a command and return its result.

        :param command: Shell command.
        :type command: str

        :param kwargs: Runner options (recorded).
        :type kwargs: dict

        :raises UnexpectedExit: If the command fails and ``warn`` is not
            set.
        :return: Result of the command.
        :rtype: Result or None
        """
        self.commands.append(command)
        self.options.append(dict(kwargs))
        fails = (
            self.fail_suffix is not None
            and command.endswith(self.fail_suffix)
        )
        result = Result(command=command, exited=1 if fails else 0)
        if fails and not kwargs.get("warn"):
            raise UnexpectedExit(result)
        return result
