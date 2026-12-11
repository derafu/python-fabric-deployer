"""Checks of the deploy lock, with a real shell in a temporary folder."""
from pathlib import Path

import pytest

from fabricator.config import SiteConfig
from fabricator.exceptions.deployer_exceptions import DeployerException
from fabricator.recipes import acquire_lock, release_lock
from tests.helpers import LocalRunner


@pytest.fixture
def config(tmp_path: Path) -> SiteConfig:
    """
    Build the configuration of a site in a temporary folder.

    :param tmp_path: Temporary folder of the test.
    :type tmp_path: Path

    :return: Site configuration.
    :rtype: SiteConfig
    """
    return SiteConfig(name="test.example", deploy_path=str(tmp_path / "app"))


def _lock_file(config: SiteConfig) -> Path:
    """
    Get the lock file of a site.

    :param config: Site configuration.
    :type config: SiteConfig

    :return: Path of the lock file.
    :rtype: Path
    """
    return Path(config["deploy_path"]) / ".deploy.lock"


def test_lock_is_created_with_its_id(config: SiteConfig) -> None:
    """The lock file is created, with the deploy path, holding its ID."""
    lock_id = acquire_lock(LocalRunner(), config)

    assert f"Lock ID: {lock_id}" in _lock_file(config).read_text()


def test_second_deploy_cannot_take_the_lock(config: SiteConfig) -> None:
    """While a deploy holds the lock, another deploy is aborted."""
    first_id = acquire_lock(LocalRunner(), config)

    with pytest.raises(DeployerException, match="locked"):
        acquire_lock(LocalRunner(), config)
    assert f"Lock ID: {first_id}" in _lock_file(config).read_text()


def test_lock_of_another_deploy_is_not_released(config: SiteConfig) -> None:
    """A deploy only releases its own lock."""
    acquire_lock(LocalRunner(), config)

    release_lock(LocalRunner(), config, "another-id")

    assert _lock_file(config).exists()


def test_own_lock_is_released(config: SiteConfig) -> None:
    """The deploy that took the lock releases it."""
    lock_id = acquire_lock(LocalRunner(), config)

    release_lock(LocalRunner(), config, lock_id)

    assert not _lock_file(config).exists()


def test_forced_unlock_releases_any_lock(config: SiteConfig) -> None:
    """``fab2 unlock`` removes the lock whoever took it."""
    acquire_lock(LocalRunner(), config)

    release_lock(LocalRunner(), config, force=True)

    assert not _lock_file(config).exists()
