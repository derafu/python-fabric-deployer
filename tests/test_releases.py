"""
Checks of the removal of a failed release.

The commands run in a real shell, on a temporary site with real release
folders and a real ``current`` symlink.
"""
import os
from pathlib import Path

import pytest

from fabricator.config import SiteConfig
from fabricator.recipes import discard_failed_release
from tests.helpers import LocalRunner


class Site:

    """Temporary site with its ``releases`` folder."""

    def __init__(self, path: Path) -> None:
        """
        Create the site folders.

        :param path: Folder of the site.
        :type path: Path
        """
        self.path = path
        self.releases = path / "releases"
        self.releases.mkdir(parents=True)
        self.current = path / "current"

    def add_release(self, name: str, mtime: int) -> Path:
        """
        Create a release folder.

        :param name: Name of the release.
        :type name: str

        :param mtime: Modification time (releases are ordered by it).
        :type mtime: int

        :return: Path of the release.
        :rtype: Path
        """
        release = self.releases / name
        release.mkdir()
        os.utime(release, (mtime, mtime))
        return release

    def config_during_deploy(self, release: Path) -> SiteConfig:
        """
        Get the configuration as ``deploy_site`` leaves it during a deploy.

        :param release: Release being deployed.
        :type release: Path

        :return: Site configuration.
        :rtype: SiteConfig
        """
        return SiteConfig(
            name="test.example",
            deploy_path=str(release),
            original_path=str(self.path),
        )


@pytest.fixture
def site(tmp_path: Path) -> Site:
    """
    Create a temporary site.

    :param tmp_path: Temporary folder of the test.
    :type tmp_path: Path

    :return: The site.
    :rtype: Site
    """
    return Site(tmp_path / "app")


def test_failed_first_deploy_leaves_no_release(site: Site) -> None:
    """Without a previous release, the failed one is removed anyway."""
    failed = site.add_release("20260102_000000_000", 2_000)

    discard_failed_release(
        LocalRunner(), site.config_during_deploy(failed), str(failed)
    )

    assert list(site.releases.iterdir()) == []


def test_failed_release_is_removed_and_current_kept(site: Site) -> None:
    """The release the site runs is never touched."""
    previous = site.add_release("20260101_000000_000", 1_000)
    site.current.symlink_to(previous)
    failed = site.add_release("20260102_000000_000", 2_000)

    discard_failed_release(
        LocalRunner(), site.config_during_deploy(failed), str(failed)
    )

    assert list(site.releases.iterdir()) == [previous]
    assert site.current.readlink() == previous


def test_current_on_failed_release_goes_back(site: Site) -> None:
    """If the site already runs the failed release, it goes back first."""
    previous = site.add_release("20260101_000000_000", 1_000)
    failed = site.add_release("20260102_000000_000", 2_000)
    site.current.symlink_to(failed)

    discard_failed_release(
        LocalRunner(), site.config_during_deploy(failed), str(failed)
    )

    assert list(site.releases.iterdir()) == [previous]
    assert site.current.readlink() == previous
