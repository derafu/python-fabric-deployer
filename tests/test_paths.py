"""
Checks that a deploy never works outside of ``sites_root``.

The paths are resolved by a real shell, with real symlinks, in a
temporary folder.
"""
from pathlib import Path

import pytest

from fabricator.config import SiteConfig
from fabricator.exceptions.deployer_exceptions import DeployerException
from fabricator.recipes import validate_paths
from tests.helpers import LocalRunner


@pytest.fixture
def sites_root(tmp_path: Path) -> Path:
    """
    Create the sites root of the test.

    :param tmp_path: Temporary folder of the test.
    :type tmp_path: Path

    :return: Sites root, inside the temporary folder.
    :rtype: Path
    """
    root = tmp_path / "sites"
    root.mkdir()
    return root


def _config(root: Path, deploy_path: Path | str) -> SiteConfig:
    """
    Build the configuration of a site under a sites root.

    :param root: Sites root.
    :type root: Path

    :param deploy_path: Deploy path of the site.
    :type deploy_path: Path or str

    :return: Site configuration.
    :rtype: SiteConfig
    """
    return SiteConfig(
        name="test.example",
        deploy_path=str(deploy_path),
        sites_root=str(root),
    )


def test_path_inside_root_is_accepted(sites_root: Path) -> None:
    """A site that doesn't exist yet, inside the root, can be deployed."""
    config = _config(sites_root, sites_root / "app.example.com")
    config["backup_path"] = str(sites_root / "app.example.com" / "backup")

    validate_paths(LocalRunner(), config)


def test_path_outside_root_is_rejected(
    sites_root: Path,
    tmp_path: Path,
) -> None:
    """A deploy path outside the root is rejected."""
    config = _config(sites_root, tmp_path / "elsewhere")

    with pytest.raises(DeployerException, match="outside of sites_root"):
        validate_paths(LocalRunner(), config)


def test_dot_dot_cannot_leave_the_root(sites_root: Path) -> None:
    """``..`` in the path can't be used to leave the root."""
    config = _config(sites_root, f"{sites_root}/app/../../etc")

    with pytest.raises(DeployerException, match="outside of sites_root"):
        validate_paths(LocalRunner(), config)


def test_symlink_out_of_the_root_is_rejected(
    sites_root: Path,
    tmp_path: Path,
) -> None:
    """A symlink inside the root that points outside of it is rejected."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (sites_root / "link").symlink_to(outside)
    config = _config(sites_root, sites_root / "link" / "app.example.com")

    with pytest.raises(DeployerException, match="outside of sites_root"):
        validate_paths(LocalRunner(), config)


def test_backup_path_outside_root_is_rejected(
    sites_root: Path,
    tmp_path: Path,
) -> None:
    """Old backups are deleted, so the backup path is checked too."""
    config = _config(sites_root, sites_root / "app.example.com")
    config["backup_path"] = str(tmp_path / "backups")

    with pytest.raises(DeployerException, match="'backup_path'"):
        validate_paths(LocalRunner(), config)


def test_relative_path_is_rejected(sites_root: Path) -> None:
    """A relative path depends on the working directory: rejected."""
    config = _config(sites_root, "sites/app.example.com")

    with pytest.raises(DeployerException, match="absolute"):
        validate_paths(LocalRunner(), config)
