"""
Checks of the exit code of the ``fab2`` tasks.

Callers like Ansible only see the exit code, so a task that fails must
end with code 1. The work of each task is replaced by fakes.
"""
import pytest
from invoke.context import Context
from invoke.exceptions import Exit

import fabfile
from fabricator.config import SiteConfig

GOOD_SITE = "good.example.com"
BAD_SITE = "bad.example.com"
SITES: dict[str, object] = {
    GOOD_SITE: {
        "deploy_path": "/var/www/sites/good.example.com",
        "requirements": "app",
    },
    BAD_SITE: {"deploy_path": "/var/www/sites/bad.example.com"},
    "invalid.example.com": {"repository": "git@example.com:a/b.git"},
}


def _does_nothing(*_args: object) -> None:
    """Fake step that succeeds without doing anything."""


def _fails(*_args: object) -> bool:
    """
    Fake step that reports a failure.

    :return: False.
    :rtype: bool
    """
    return False


class FakeDeploy:

    """
    Fake ``deploy_site``: fails for ``BAD_SITE``.

    Records the sites deployed and how each one would install its
    dependencies (``requirements``, ``txt`` when unset).
    """

    def __init__(self) -> None:
        """Initialize the lists of deployed sites."""
        self.sites: list[str] = []
        self.requirements: list[str] = []

    def __call__(self, _c: object, config: SiteConfig) -> bool:
        """
        Pretend to deploy a site.

        :param _c: Runner (unused).
        :type _c: object

        :param config: Site configuration.
        :type config: SiteConfig

        :return: False for ``BAD_SITE``, True otherwise.
        :rtype: bool
        """
        self.sites.append(config["name"])
        self.requirements.append(config.get("requirements", "txt"))
        return config["name"] != BAD_SITE


@pytest.fixture
def fake_deploy(monkeypatch: pytest.MonkeyPatch) -> FakeDeploy:
    """
    Load the test sites and replace ``deploy_site`` with a fake.

    :param monkeypatch: Pytest's monkeypatch fixture.
    :type monkeypatch: pytest.MonkeyPatch

    :return: The fake ``deploy_site``.
    :rtype: FakeDeploy
    """
    monkeypatch.delenv("DEPLOYER_HOST", raising=False)
    monkeypatch.setattr(fabfile, "load_sites", lambda: dict(SITES))
    fake = FakeDeploy()
    monkeypatch.setattr(fabfile, "deploy_site", fake)
    return fake


def test_successful_deploy_exits_with_zero(fake_deploy: FakeDeploy) -> None:
    """A deploy that works ends normally."""
    fabfile.deploy(Context(), GOOD_SITE)

    assert fake_deploy.sites == [GOOD_SITE]


def test_requirements_come_from_sites_yml(fake_deploy: FakeDeploy) -> None:
    """Without ``--requirements``, the site's own setting is used."""
    fabfile.deploy(Context(), GOOD_SITE)

    assert fake_deploy.requirements == ["app"]


def test_requirements_option_overrides_sites_yml(
    fake_deploy: FakeDeploy,
) -> None:
    """``--requirements`` changes how one deploy installs dependencies."""
    fabfile.deploy(Context(), GOOD_SITE, requirements="txt")

    assert fake_deploy.requirements == ["txt"]


def test_invalid_requirements_option_exits_with_one(
    fake_deploy: FakeDeploy,
) -> None:
    """An invalid ``--requirements`` stops before deploying anything."""
    with pytest.raises(Exit) as exit_info:
        fabfile.deploy(Context(), GOOD_SITE, requirements="app; rm -rf x")

    assert exit_info.value.code == 1
    assert fake_deploy.sites == []


def test_failed_deploy_exits_with_one(fake_deploy: FakeDeploy) -> None:
    """A failed deploy ends with exit code 1."""
    with pytest.raises(Exit) as exit_info:
        fabfile.deploy(Context(), BAD_SITE)

    assert exit_info.value.code == 1
    assert fake_deploy.sites == [BAD_SITE]


@pytest.mark.parametrize(
    "site", ["missing.example.com", "invalid.example.com"]
)
def test_missing_or_invalid_site_exits_with_one(
    fake_deploy: FakeDeploy,
    site: str,
) -> None:
    """A site not in sites.yml, or without deploy_path, is never deployed."""
    with pytest.raises(Exit) as exit_info:
        fabfile.deploy(Context(), site)

    assert exit_info.value.code == 1
    assert fake_deploy.sites == []


def test_deploy_all_tries_every_site_then_fails(
    fake_deploy: FakeDeploy,
) -> None:
    """One failed site doesn't stop the others, but the task fails."""
    with pytest.raises(Exit) as exit_info:
        fabfile.deploy_all(Context())

    assert fake_deploy.sites == [GOOD_SITE, BAD_SITE]
    assert fake_deploy.requirements == ["app", "txt"]
    assert exit_info.value.code == 1
    assert exit_info.value.message == (
        f"Failed sites: {BAD_SITE}, invalid.example.com"
    )


def test_rollback_without_previous_release_exits_with_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A rollback that can't roll back ends with exit code 1."""
    monkeypatch.delenv("DEPLOYER_HOST", raising=False)
    monkeypatch.setattr(fabfile, "load_sites", lambda: dict(SITES))
    monkeypatch.setattr(fabfile, "validate_paths", _does_nothing)
    monkeypatch.setattr(fabfile, "rollback_to_previous_release", _fails)

    with pytest.raises(Exit) as exit_info:
        fabfile.rollback(Context(), GOOD_SITE)

    assert exit_info.value.code == 1


def test_failed_restart_exits_with_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A restart whose script fails ends with exit code 1."""
    monkeypatch.delenv("DEPLOYER_HOST", raising=False)
    monkeypatch.setattr(fabfile, "load_sites", lambda: dict(SITES))
    monkeypatch.setattr(fabfile, "restart_services", _fails)

    with pytest.raises(Exit) as exit_info:
        fabfile.restart_site(Context(), GOOD_SITE)

    assert exit_info.value.code == 1
