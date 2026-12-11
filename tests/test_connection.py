"""
Checks of how the runner of a site is chosen.

``DEPLOYER_HOST`` is an input of ``get_connection``: the tests set or
remove it in the environment. No code is replaced.
"""
import pytest
from fabric2 import Connection
from invoke.context import Context

from fabfile import get_connection
from fabricator.config import SiteConfig
from fabricator.exceptions.deployer_exceptions import DeployerException
from fabricator.runners import DockerRunner

DEPLOY_PATH = "/var/www/sites/app.example.com"


@pytest.fixture(autouse=True)
def no_deployer_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Start every test without ``DEPLOYER_HOST`` in the environment.

    :param monkeypatch: Pytest's monkeypatch fixture.
    :type monkeypatch: pytest.MonkeyPatch
    """
    monkeypatch.delenv("DEPLOYER_HOST", raising=False)
    monkeypatch.delenv("DEPLOYER_USER", raising=False)
    monkeypatch.delenv("DEPLOYER_PORT", raising=False)


def test_local_site_runs_locally() -> None:
    """A site without runner nor host runs its commands locally."""
    config = SiteConfig(name="app.example.com", deploy_path=DEPLOY_PATH)

    runner = get_connection(Context(), config)

    assert type(runner) is Context


def test_docker_site_runs_in_its_container_as_admin() -> None:
    """A docker site runs in its container, as admin unless configured."""
    config = SiteConfig(
        name="app.example.com",
        deploy_path=DEPLOY_PATH,
        runner="docker",
        docker_container="python314-caddy",
    )

    runner = get_connection(Context(), config)

    assert isinstance(runner, DockerRunner)
    assert runner.container_name == "python314-caddy"
    assert runner.user == "admin"


def test_docker_site_without_container_is_rejected() -> None:
    """A docker site must say which container to use."""
    config = SiteConfig(
        name="app.example.com", deploy_path=DEPLOY_PATH, runner="docker"
    )

    with pytest.raises(DeployerException, match="docker_container"):
        get_connection(Context(), config)


def test_deployer_host_overrides_the_site_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``DEPLOYER_HOST`` sends every command to that host over SSH."""
    monkeypatch.setenv("DEPLOYER_HOST", "deploy.example.com")
    monkeypatch.setenv("DEPLOYER_USER", "deployer")
    monkeypatch.setenv("DEPLOYER_PORT", "2222")
    config = SiteConfig(
        name="app.example.com",
        deploy_path=DEPLOY_PATH,
        runner="docker",
        docker_container="python314-caddy",
    )

    runner = get_connection(Context(), config)

    assert isinstance(runner, Connection)
    assert (runner.host, runner.user, runner.port) == (
        "deploy.example.com", "deployer", 2222,
    )
