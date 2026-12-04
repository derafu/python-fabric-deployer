"""
Checks of how a deploy handles a failing step.

The steps of ``deploy_site`` are replaced by fakes that record their
calls, so each test only decides which step fails and how.
"""
from collections.abc import Callable

import pytest
from invoke.exceptions import UnexpectedExit
from invoke.runners import Result

from fabricator import deploy
from fabricator.config import SiteConfig
from fabricator.exceptions.deployer_exceptions import DeployerException
from fabricator.recipes import migrate
from tests.helpers import RecordingRunner

DEPLOY_PATH = "/var/www/sites/app.example.com"
RELEASE_PATH = f"{DEPLOY_PATH}/releases/20260101_000000_000"
LOCK_ID = "lock-of-this-deploy"

# Steps of deploy_site that only do their work (no return value)
PLAIN_STEPS = (
    "check_remote", "validate_paths", "create_backup", "update_code",
    "cleanup_old_releases", "shared_files", "set_writable_dirs",
    "install_deps", "migrate", "collect_static",
    "symlink_release_to_current",
)


class FakeSteps:

    """Fake steps of ``deploy_site`` that record what was called."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """
        Replace every step of ``deploy_site``.

        :param monkeypatch: Pytest's monkeypatch fixture.
        :type monkeypatch: pytest.MonkeyPatch
        """
        self.called: list[str] = []
        self.released_locks: list[tuple[str, str]] = []
        self.discarded: list[str] = []
        self.services_restart = True
        self._monkeypatch = monkeypatch
        for name in PLAIN_STEPS:
            monkeypatch.setattr(deploy, name, self._recorder(name))
        monkeypatch.setattr(deploy, "acquire_lock", self._acquire_lock)
        monkeypatch.setattr(
            deploy, "deploy_to_release_folder", self._deploy_to_release
        )
        monkeypatch.setattr(deploy, "release_lock", self._release_lock)
        monkeypatch.setattr(
            deploy, "discard_failed_release", self._discard
        )
        monkeypatch.setattr(deploy, "restart_services", self._restart)

    def _recorder(self, name: str) -> Callable[..., None]:
        """
        Build a fake step that records its name.

        :param name: Name of the step.
        :type name: str

        :return: Fake step.
        :rtype: Callable
        """
        def step(*_args: object, **_kwargs: object) -> None:
            self.called.append(name)
        return step

    def fail(self, name: str, error: Exception) -> None:
        """
        Make a step fail.

        :param name: Name of the step.
        :type name: str

        :param error: Exception the step raises.
        :type error: Exception
        """
        def step(*_args: object, **_kwargs: object) -> None:
            self.called.append(name)
            raise error
        self._monkeypatch.setattr(deploy, name, step)

    def _acquire_lock(self, *_args: object) -> str:
        """
        Fake ``acquire_lock``.

        :return: Lock ID.
        :rtype: str
        """
        self.called.append("acquire_lock")
        return LOCK_ID

    def _deploy_to_release(self, *_args: object) -> str:
        """
        Fake ``deploy_to_release_folder``.

        :return: Path of the new release.
        :rtype: str
        """
        self.called.append("deploy_to_release_folder")
        return RELEASE_PATH

    def _release_lock(
        self,
        _c: object,
        config: SiteConfig,
        lock_id: str = "",
    ) -> None:
        """
        Fake ``release_lock``: records the path and lock released.

        :param _c: Runner (unused).
        :type _c: object

        :param config: Site configuration.
        :type config: SiteConfig

        :param lock_id: Lock ID.
        :type lock_id: str
        """
        self.released_locks.append((config["deploy_path"], lock_id))

    def _discard(self, _c: object, _config: object, release: str) -> None:
        """
        Fake ``discard_failed_release``: records the release removed.

        :param _c: Runner (unused).
        :type _c: object

        :param _config: Site configuration (unused).
        :type _config: object

        :param release: Path of the failed release.
        :type release: str
        """
        self.discarded.append(release)

    def _restart(self, *_args: object) -> bool:
        """
        Fake ``restart_services``.

        :return: ``services_restart`` (True unless a test changes it).
        :rtype: bool
        """
        self.called.append("restart_services")
        return self.services_restart


def _command_failure(command: str) -> UnexpectedExit:
    """
    Build the error invoke raises when a command exits with an error.

    :param command: Failed command.
    :type command: str

    :return: The error.
    :rtype: UnexpectedExit
    """
    return UnexpectedExit(Result(command=command, exited=1))


@pytest.fixture
def steps(monkeypatch: pytest.MonkeyPatch) -> FakeSteps:
    """
    Replace the steps of ``deploy_site`` with fakes.

    :param monkeypatch: Pytest's monkeypatch fixture.
    :type monkeypatch: pytest.MonkeyPatch

    :return: The fake steps.
    :rtype: FakeSteps
    """
    return FakeSteps(monkeypatch)


def _deploy() -> bool:
    """
    Run ``deploy_site`` on a test site.

    :return: Result of ``deploy_site``.
    :rtype: bool
    """
    config = SiteConfig(name="app.example.com", deploy_path=DEPLOY_PATH)
    return deploy.deploy_site(RecordingRunner(), config)


def test_successful_deploy(steps: FakeSteps) -> None:
    """All the steps run, the lock is released, nothing is rolled back."""
    assert _deploy() is True

    assert steps.called[-1] == "restart_services"
    assert steps.discarded == []
    assert steps.released_locks == [(DEPLOY_PATH, LOCK_ID)]


def test_failed_command_before_the_release(steps: FakeSteps) -> None:
    """
    A command that fails (e.g. ``git clone``) stops the deploy cleanly.

    The deploy reports the failure instead of raising, nothing is
    discarded (no release was created) and the lock is released.
    """
    steps.fail("update_code", _command_failure("git clone"))

    assert _deploy() is False

    assert "deploy_to_release_folder" not in steps.called
    assert steps.discarded == []
    assert steps.released_locks == [(DEPLOY_PATH, LOCK_ID)]


def test_failed_command_after_the_release(steps: FakeSteps) -> None:
    """
    A command that fails after the release exists discards that release.

    The lock is released on the site's base path, not on the release.
    """
    steps.fail("collect_static", _command_failure("collectstatic"))

    assert _deploy() is False

    assert "symlink_release_to_current" not in steps.called
    assert steps.discarded == [RELEASE_PATH]
    assert steps.released_locks == [(DEPLOY_PATH, LOCK_ID)]


def test_deployer_error_after_the_release(steps: FakeSteps) -> None:
    """A step that raises DeployerException is handled the same way."""
    steps.fail("migrate", DeployerException("Migration validation failed."))

    assert _deploy() is False

    assert steps.discarded == [RELEASE_PATH]
    assert steps.released_locks == [(DEPLOY_PATH, LOCK_ID)]


def test_failed_restart_fails_the_deploy_without_rollback(
    steps: FakeSteps,
) -> None:
    """
    If only the restart fails, the deploy fails but keeps the new code.

    Going back would most likely fail to restart too: the deploy is
    reported as failed so someone checks the services.
    """
    steps.services_restart = False

    assert _deploy() is False

    assert steps.called[-1] == "restart_services"
    assert steps.discarded == []
    assert steps.released_locks == [(DEPLOY_PATH, LOCK_ID)]


def test_failed_migration_becomes_a_deployer_error() -> None:
    """``migrate`` reports a failing ``manage.py migrate`` as its error."""
    runner = RecordingRunner(fail_suffix="python manage.py migrate'")
    config = SiteConfig(name="app.example.com", deploy_path=RELEASE_PATH)

    with pytest.raises(DeployerException, match="Migration error"):
        migrate(runner, config)
    assert not any("db_seed" in command for command in runner.commands)
