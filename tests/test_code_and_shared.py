"""
Checks of the code checkout and of the shared files and folders.

The real commands (``find``, ``git``, ``mv``, ``ln``) run in a local
shell, on a temporary site and a local Git repository.
"""
import subprocess
from pathlib import Path

import pytest

from fabricator.config import SiteConfig
from fabricator.recipes import shared_files, update_code
from tests.helpers import LocalRunner

# Entries of deploy_path that a new checkout must never remove
KEPT_ENTRIES = (
    "env", "releases", "current", ".deploy.lock", "shared", "backup",
)


def _git(*args: str, cwd: Path) -> None:
    """
    Run a Git command.

    :param args: Arguments of ``git``.
    :type args: str

    :param cwd: Folder to run it in.
    :type cwd: Path
    """
    subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@invalid",
         *args],
        cwd=cwd, check=True, capture_output=True,
    )


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """
    Create a local Git repository with a ``release`` branch.

    :param tmp_path: Temporary folder of the test.
    :type tmp_path: Path

    :return: Path of the repository.
    :rtype: Path
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _git("init", "-q", "-b", "main", cwd=repo)
    (repo / "manage.py").write_text("# main\n")
    _git("add", "-A", cwd=repo)
    _git("commit", "-qm", "main", cwd=repo)
    _git("checkout", "-qb", "release", cwd=repo)
    (repo / "manage.py").write_text("# release\n")
    _git("commit", "-qam", "release", cwd=repo)
    return repo


def test_checkout_clones_the_branch_and_keeps_site_data(
    tmp_path: Path,
    repository: Path,
) -> None:
    """
    The branch is cloned and leftovers are removed, never site data.

    The env file, releases, current, lock, shared files and backups stay.
    """
    site = tmp_path / "app"
    site.mkdir()
    for name in KEPT_ENTRIES:
        (site / name).write_text(name)
    (site / "leftover.txt").write_text("old")
    (site / "__clone_tmp__").mkdir()
    (site / "__clone_tmp__" / "stale.py").write_text("old clone")
    config = SiteConfig(
        name="test.example",
        deploy_path=str(site),
        repository=str(repository),
        branch="release",
    )

    update_code(LocalRunner(), config)

    clone = site / "__clone_tmp__"
    assert (clone / "manage.py").read_text() == "# release\n"
    assert not (clone / "stale.py").exists()
    assert not (site / "leftover.txt").exists()
    for name in KEPT_ENTRIES:
        assert (site / name).read_text() == name


class Release:

    """Temporary site with a new release, as during a deploy."""

    def __init__(self, path: Path) -> None:
        """
        Create the site and its new release.

        :param path: Base folder of the site.
        :type path: Path
        """
        self.base = path
        self.shared = path / "shared"
        self.release = path / "releases" / "20260101_000000_000"
        self.release.mkdir(parents=True)

    def config(
        self,
        files: list[str] | None = None,
        dirs: list[str] | None = None,
    ) -> SiteConfig:
        """
        Get the configuration as ``deploy_site`` leaves it during a deploy.

        :param files: ``shared_files``.
        :type files: list[str] or None

        :param dirs: ``shared_dirs``.
        :type dirs: list[str] or None

        :return: Site configuration.
        :rtype: SiteConfig
        """
        config = SiteConfig(
            name="test.example",
            deploy_path=str(self.release),
            original_path=str(self.base),
        )
        if files is not None:
            config["shared_files"] = files
        if dirs is not None:
            config["shared_dirs"] = dirs
        return config


@pytest.fixture
def release(tmp_path: Path) -> Release:
    """
    Create a temporary site with a new release.

    :param tmp_path: Temporary folder of the test.
    :type tmp_path: Path

    :return: The site.
    :rtype: Release
    """
    return Release(tmp_path / "app")


def test_existing_shared_file_is_linked_unchanged(release: Release) -> None:
    """The site's env (kept in shared/) is linked into each new release."""
    release.shared.mkdir()
    (release.shared / "env").write_text("SECRET_KEY=production\n")

    shared_files(LocalRunner(), release.config(files=["env"]))

    assert (release.release / "env").readlink() == release.shared / "env"
    assert (release.release / "env").read_text() == "SECRET_KEY=production\n"


def test_missing_shared_file_is_created_empty(release: Release) -> None:
    """On the first deploy the shared file is created, empty, and linked."""
    shared_files(LocalRunner(), release.config(files=["env"]))

    assert (release.shared / "env").read_text() == ""
    assert (release.release / "env").readlink() == release.shared / "env"


def test_release_folder_moves_to_shared(release: Release) -> None:
    """
    A folder that only exists in the release moves to shared/.

    Its content is kept and the release links to it, so it survives the
    next deploys.
    """
    (release.release / "media").mkdir()
    (release.release / "media" / "logo.png").write_bytes(b"png")

    shared_files(LocalRunner(), release.config(dirs=["media"]))

    assert (release.shared / "media" / "logo.png").read_bytes() == b"png"
    assert (release.release / "media").readlink() == release.shared / "media"


def test_missing_shared_folder_is_created(release: Release) -> None:
    """On the first deploy the shared folder is created and linked."""
    shared_files(LocalRunner(), release.config(dirs=["media"]))

    assert (release.shared / "media").is_dir()
    assert (release.release / "media").readlink() == release.shared / "media"


def test_release_file_never_overwrites_shared_file(release: Release) -> None:
    """
    A file of the repository never replaces the site's shared file.

    E.g. an env committed by mistake must not overwrite the production
    env: the shared one is kept and the release links to it.
    """
    release.shared.mkdir()
    (release.shared / "env").write_text("SECRET_KEY=production\n")
    (release.release / "env").write_text("SECRET_KEY=from-repo\n")

    shared_files(LocalRunner(), release.config(files=["env"]))

    assert (release.shared / "env").read_text() == "SECRET_KEY=production\n"
    assert (release.release / "env").readlink() == release.shared / "env"


def test_release_folder_never_overwrites_shared_folder(
    release: Release,
) -> None:
    """
    A folder of the repository never replaces nor nests into the shared one.

    The shared folder keeps its own files (e.g. uploads) and the release
    links to it.
    """
    (release.shared / "media").mkdir(parents=True)
    (release.shared / "media" / "upload.png").write_bytes(b"upload")
    (release.release / "media").mkdir()
    (release.release / "media" / "from-repo.png").write_bytes(b"repo")

    shared_files(LocalRunner(), release.config(dirs=["media"]))

    assert sorted(p.name for p in (release.shared / "media").iterdir()) == [
        "upload.png",
    ]
    assert (release.release / "media").readlink() == release.shared / "media"
