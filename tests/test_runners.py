"""Checks of the Docker runner."""
from fabricator.runners import DockerRunner
from tests.helpers import RecordingRunner


def test_commands_run_in_the_container_as_its_user() -> None:
    """
    Each command runs with ``docker exec`` as the configured user.

    Running as another user (root) would leave files the deploying user
    can't touch in later deploys.
    """
    inner = RecordingRunner()
    runner = DockerRunner("python314-caddy", inner, user="admin")

    runner.run("test -d /var/www/sites", warn=True, hide=True)

    assert inner.commands == [
        "docker exec -u admin python314-caddy test -d /var/www/sites",
    ]
    assert inner.options == [{"warn": True, "hide": True}]
