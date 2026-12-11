"""
Checks of the release folders: creation, ``current`` and cleanup.

The real commands run in a local shell, on a temporary site.
"""
import os
from pathlib import Path

import pytest

from fabricator.config import SiteConfig
from fabricator.recipes import (
    cleanup_old_releases,
    deploy_to_release_folder,
    symlink_release_to_current,
)
from tests.helpers import LocalRunner


@pytest.fixture
def site(tmp_path: Path) -> Path:
    """
    Create the base folder of a temporary site.

    :param tmp_path: Temporary folder of the test.
    :type tmp_path: Path

    :return: Base folder (``deploy_path``) of the site.
    :rtype: Path
    """
    path = tmp_path / "app"
    path.mkdir()
    return path


def _config(deploy_path: Path, **values: list[str]) -> SiteConfig:
    """
    Build the configuration of the test site.

    :param deploy_path: Deploy path of the site.
    :type deploy_path: Path

    :param values: ``shared_files``, if given.
    :type values: list[str]

    :return: Site configuration.
    :rtype: SiteConfig
    """
    config = SiteConfig(name="test.example", deploy_path=str(deploy_path))
    if "shared_files" in values:
        config["shared_files"] = values["shared_files"]
    return config


def _add_release(site: Path, name: str, mtime: int) -> Path:
    """
    Create a release folder (releases are ordered by modification time).

    :param site: Base folder of the site.
    :type site: Path

    :param name: Name of the release.
    :type name: str

    :param mtime: Modification time of the folder.
    :type mtime: int

    :return: Path of the release.
    :rtype: Path
    """
    release = site / "releases" / name
    release.mkdir(parents=True)
    os.utime(release, (mtime, mtime))
    return release


def test_clone_becomes_a_new_release_with_env(site: Path) -> None:
    """
    The cloned code is moved to a new release that links the site's env.

    The clone folder is left empty for the next deploy.
    """
    (site / "__clone_tmp__").mkdir()
    (site / "__clone_tmp__" / "manage.py").write_text("# code\n")

    release = Path(deploy_to_release_folder(LocalRunner(), _config(site)))

    assert release.parent == site / "releases"
    assert (release / "manage.py").read_text() == "# code\n"
    assert (release / "env").readlink() == site / "env"
    assert not (site / "__clone_tmp__").exists()


def test_env_managed_by_shared_files_is_not_linked(site: Path) -> None:
    """With ``env`` in shared_files, the shared step links it instead."""
    (site / "__clone_tmp__").mkdir()

    release = Path(deploy_to_release_folder(
        LocalRunner(), _config(site, shared_files=["env"])
    ))

    assert not (release / "env").is_symlink()


def test_current_points_to_the_new_release(site: Path) -> None:
    """``current`` is switched from the old release to the new one."""
    old = _add_release(site, "20260101_000000_000", 1_000)
    new = _add_release(site, "20260102_000000_000", 2_000)
    (site / "current").symlink_to(old)
    config = _config(new)
    config["original_path"] = str(site)

    symlink_release_to_current(LocalRunner(), config)

    assert (site / "current").readlink() == new


def test_cleanup_keeps_the_most_recent_releases(site: Path) -> None:
    """Only the ``keep`` most recent releases stay."""
    releases = [
        _add_release(site, f"2026010{day}_000000_000", day * 1_000)
        for day in range(1, 5)
    ]

    cleanup_old_releases(LocalRunner(), _config(releases[-1]), keep=2)

    assert sorted((site / "releases").iterdir()) == releases[2:]


def test_cleanup_with_few_releases_removes_nothing(site: Path) -> None:
    """With fewer releases than ``keep``, nothing is removed."""
    releases = [
        _add_release(site, f"2026010{day}_000000_000", day * 1_000)
        for day in range(1, 3)
    ]

    cleanup_old_releases(LocalRunner(), _config(releases[-1]), keep=5)

    assert sorted((site / "releases").iterdir()) == releases
