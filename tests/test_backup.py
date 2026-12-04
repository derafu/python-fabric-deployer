"""
Checks of the backup made before each deploy.

The real commands (``tar``, ``ls``, ``rm``) run in a local shell, on a
temporary site.
"""
import os
import tarfile
from pathlib import Path

import pytest

from fabricator.config import SiteConfig
from fabricator.recipes import create_backup
from tests.helpers import LocalRunner

SITE = "test.example"
RELEASE = "20260101_000000_000"
MAX_BACKUPS = 2


class Site:

    """Temporary site whose ``current`` points to a release."""

    def __init__(self, path: Path) -> None:
        """
        Create the site, a release with a file and ``current``.

        :param path: Base folder of the site.
        :type path: Path
        """
        self.path = path
        self.backups = path / "backup"
        release = path / "releases" / RELEASE
        release.mkdir(parents=True)
        (release / "manage.py").write_text("# code\n")
        (path / "current").symlink_to(release)

    def config(self, max_backups: int = 5) -> SiteConfig:
        """
        Get the configuration of the site, with backups enabled.

        :param max_backups: Backups to keep.
        :type max_backups: int

        :return: Site configuration.
        :rtype: SiteConfig
        """
        return SiteConfig(
            name=SITE,
            deploy_path=str(self.path),
            backup_path=str(self.backups),
            max_backups=max_backups,
        )

    def own_backups(self) -> list[Path]:
        """
        Get this site's backups.

        :return: Backups of the site, sorted by name.
        :rtype: list[Path]
        """
        return sorted(self.backups.glob(f"{SITE}_*.tar.gz"))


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


def _old_backup(site: Site, name: str, mtime: int) -> Path:
    """
    Create an old backup file.

    :param site: The site.
    :type site: Site

    :param name: Name of the file.
    :type name: str

    :param mtime: Modification time (backups are ordered by it).
    :type mtime: int

    :return: Path of the file.
    :rtype: Path
    """
    site.backups.mkdir(exist_ok=True)
    path = site.backups / name
    path.write_bytes(b"old")
    os.utime(path, (mtime, mtime))
    return path


def test_backup_holds_the_current_release(site: Site) -> None:
    """The backup is a tar.gz of the release that ``current`` points to."""
    create_backup(LocalRunner(), site.config())

    [backup] = site.own_backups()
    with tarfile.open(backup) as archive:
        names = archive.getnames()
    assert f"{RELEASE}/manage.py" in names


def test_only_the_most_recent_backups_are_kept(site: Site) -> None:
    """
    Old backups beyond ``max_backups`` are removed, newest kept.

    Backups of other sites in the same folder are never touched.
    """
    oldest = _old_backup(site, f"{SITE}_20250101000000.tar.gz", 1_000)
    newer = _old_backup(site, f"{SITE}_20250102000000.tar.gz", 2_000)
    other_site = _old_backup(site, "other.example_20250101.tar.gz", 500)

    create_backup(LocalRunner(), site.config(max_backups=MAX_BACKUPS))

    backups = site.own_backups()
    assert len(backups) == MAX_BACKUPS
    assert newer in backups
    assert not oldest.exists()
    assert other_site.exists()


def test_first_deploy_makes_no_backup(tmp_path: Path) -> None:
    """Without ``current`` (first deploy) there is nothing to back up."""
    config = SiteConfig(
        name=SITE,
        deploy_path=str(tmp_path / "app"),
        backup_path=str(tmp_path / "backup"),
    )

    create_backup(LocalRunner(), config)

    assert not (tmp_path / "backup").exists()


def test_site_without_backup_path_makes_no_backup(site: Site) -> None:
    """Backups are optional: without ``backup_path`` none is made."""
    config = SiteConfig(name=SITE, deploy_path=str(site.path))

    create_backup(LocalRunner(), config)

    assert not site.backups.exists()
