"""
Checks of the migrations and ``db_seed`` step.

The real commands run in a local shell, on a temporary site whose
``manage.py`` is a small script that logs the commands it gets and
answers like Django: ``help <command>`` fails for an unknown command.
"""
import sys
from pathlib import Path

import pytest

from fabricator.config import SiteConfig
from fabricator.exceptions.deployer_exceptions import DeployerException
from fabricator.recipes import migrate
from tests.helpers import LocalRunner

MANAGE_PY = """\
import sys
from pathlib import Path

args = sys.argv[1:]
with Path(__file__).with_name("manage.log").open("a") as log:
    log.write(" ".join(args) + "\\n")
commands = {{"migrate"}} | ({{"db_seed"}} if {has_db_seed} else set())
if args[0] == "help":
    sys.exit(0 if args[1] in commands else 1)
sys.exit({db_seed_exit} if args[0] == "db_seed" else 0)
"""


def _site(path: Path, *, has_db_seed: bool, db_seed_exit: int = 0) -> Path:
    """
    Create a site whose ``manage.py`` logs the commands it gets.

    :param path: Folder of the site.
    :type path: Path

    :param has_db_seed: Whether the site has a ``db_seed`` command.
    :type has_db_seed: bool

    :param db_seed_exit: Exit code of ``db_seed``.
    :type db_seed_exit: int

    :return: Folder of the site.
    :rtype: Path
    """
    bin_dir = path / "venv" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "python").symlink_to(sys.executable)
    (bin_dir / "activate").write_text(
        f"PATH='{bin_dir}':\"$PATH\"\nexport PATH\n"
    )
    (path / "manage.py").write_text(MANAGE_PY.format(
        has_db_seed=has_db_seed, db_seed_exit=db_seed_exit,
    ))
    return path


def _commands(site: Path) -> list[str]:
    """
    Get the ``manage.py`` commands that were run.

    :param site: Folder of the site.
    :type site: Path

    :return: Commands, in order.
    :rtype: list[str]
    """
    return (site / "manage.log").read_text().splitlines()


def _config(site: Path) -> SiteConfig:
    """
    Get the configuration of the site.

    :param site: Folder of the site.
    :type site: Path

    :return: Site configuration.
    :rtype: SiteConfig
    """
    return SiteConfig(name="test.example", deploy_path=str(site))


def test_db_seed_runs_after_the_migrations(tmp_path: Path) -> None:
    """A site with db_seed runs it once the migrations are applied."""
    site = _site(tmp_path / "app", has_db_seed=True)

    migrate(LocalRunner(), _config(site))

    assert _commands(site) == [
        "migrate --plan", "migrate", "help db_seed", "db_seed",
    ]


def test_site_without_db_seed_skips_it(tmp_path: Path) -> None:
    """A site without the db_seed command deploys without running it."""
    site = _site(tmp_path / "app", has_db_seed=False)

    migrate(LocalRunner(), _config(site))

    assert "db_seed" not in _commands(site)


def test_failed_db_seed_stops_the_deploy(tmp_path: Path) -> None:
    """A db_seed that fails stops the deploy (it used to be ignored)."""
    site = _site(tmp_path / "app", has_db_seed=True, db_seed_exit=1)

    with pytest.raises(DeployerException, match="db_seed execution failed"):
        migrate(LocalRunner(), _config(site))
