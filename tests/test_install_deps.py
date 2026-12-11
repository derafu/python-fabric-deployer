"""
Checks of the installation of a site's dependencies.

The commands run in a real shell, in a temporary site whose virtualenv
is fake: its ``python -m pip`` and its ``pip`` only write the arguments
they get to a log file, and any other ``python`` call runs the real
interpreter.
"""
import sys
from pathlib import Path

import pytest

from fabricator.config import SiteConfig
from fabricator.recipes import install_deps
from tests.helpers import LocalRunner

# pyproject.toml like bhexpress's: not a package, run-time dependencies
# in the "app" group and development tools in "dev".
PYPROJECT_WITH_GROUPS = (
    '[dependency-groups]\n'
    'app = ["Django==5.2.17"]\n'
    'dev = ["ruff==0.16.3"]\n'
)


class FakeSite:

    """Temporary site with a fake virtualenv that logs pip calls."""

    def __init__(self, path: Path) -> None:
        """
        Create the site and its fake virtualenv.

        :param path: Folder of the site.
        :type path: Path
        """
        self.path = path
        self.python_pip_log = path / "python-pip.log"
        self.pip_log = path / "pip.log"
        self.playwright_log = path / "playwright.log"
        bin_dir = path / "venv" / "bin"
        bin_dir.mkdir(parents=True)
        self._script(bin_dir / "python", (
            'if [ "$1" = "-m" ] && [ "$2" = "pip" ]; then\n'
            "    shift 2\n"
            f"    printf '%s\\n' \"$@\" > '{self.python_pip_log}'\n"
            "    exit 0\n"
            "fi\n"
            f"exec '{sys.executable}' \"$@\"\n"
        ))
        self._script(
            bin_dir / "pip",
            f"printf '%s\\n' \"$@\" > '{self.pip_log}'\n",
        )
        self._script(
            bin_dir / "playwright",
            f"echo \"$*\" >> '{self.playwright_log}'\n",
        )
        (bin_dir / "activate").write_text(
            f"PATH='{bin_dir}':\"$PATH\"\nexport PATH\n"
        )

    @staticmethod
    def _script(path: Path, body: str) -> None:
        """
        Write an executable shell script.

        :param path: Path of the script.
        :type path: Path

        :param body: Commands of the script.
        :type body: str
        """
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    def write(self, name: str, content: str) -> None:
        """
        Write a file of the site.

        :param name: Name of the file.
        :type name: str

        :param content: Content of the file.
        :type content: str
        """
        (self.path / name).write_text(content)

    def config(self, requirements: str | None = None) -> SiteConfig:
        """
        Get the configuration of the site.

        :param requirements: Value of ``requirements``, or None to leave
            it unset (``txt``).
        :type requirements: str or None

        :return: Site configuration.
        :rtype: SiteConfig
        """
        config = SiteConfig(name="test.example", deploy_path=str(self.path))
        if requirements is not None:
            config["requirements"] = requirements
        return config

    def playwright_calls(self) -> list[str]:
        """
        Get the ``playwright`` commands that were run.

        :return: Arguments of each call, in order.
        :rtype: list[str]
        """
        if not self.playwright_log.exists():
            return []
        return self.playwright_log.read_text().splitlines()

    def pip_installs(self) -> dict[str, list[str]]:
        """
        Get the pip calls made, by how pip was called.

        :return: Arguments of ``pip`` (requirements.txt, through the
            activated virtualenv) and of ``python -m pip`` (dependency
            group), for the ones that were called.
        :rtype: dict[str, list[str]]
        """
        calls: dict[str, list[str]] = {}
        if self.pip_log.exists():
            calls["pip"] = self.pip_log.read_text().splitlines()
        if self.python_pip_log.exists():
            calls["python -m pip"] = (
                self.python_pip_log.read_text().splitlines()
            )
        return calls


@pytest.fixture
def site(tmp_path: Path) -> FakeSite:
    """
    Create a temporary site with a fake virtualenv.

    :param tmp_path: Temporary folder of the test.
    :type tmp_path: Path

    :return: The site.
    :rtype: FakeSite
    """
    return FakeSite(tmp_path / "site")


def test_requirements_txt_is_the_default(site: FakeSite) -> None:
    """
    A site without ``requirements`` installs requirements.txt.

    Sites that don't declare it keep installing exactly as before, even
    if they also have a pyproject.toml with dependency groups.
    """
    site.write("requirements.txt", "Django==5.2.7\n")
    site.write("pyproject.toml", PYPROJECT_WITH_GROUPS)

    install_deps(LocalRunner(), site.config())

    assert site.pip_installs() == {
        "pip": ["install", "--prefer-binary", "-r", "requirements.txt"],
    }


def test_txt_installs_requirements_txt(site: FakeSite) -> None:
    """``requirements: txt`` installs requirements.txt."""
    site.write("requirements.txt", "Django==5.2.7\n")
    site.write("pyproject.toml", PYPROJECT_WITH_GROUPS)

    install_deps(LocalRunner(), site.config("txt"))

    assert site.pip_installs() == {
        "pip": ["install", "--prefer-binary", "-r", "requirements.txt"],
    }


def test_dependency_group_is_installed(site: FakeSite) -> None:
    """
    ``requirements: app`` installs that group with ``pip --group``.

    Only that group: pip reads it from pyproject.toml, the site is not
    installed as a package and requirements.txt is not used.
    """
    site.write("requirements.txt", "Django==5.2.7\n")
    site.write("pyproject.toml", PYPROJECT_WITH_GROUPS)

    install_deps(LocalRunner(), site.config("app"))

    assert site.pip_installs() == {
        "python -m pip": ["install", "--prefer-binary", "--group", "app"],
    }


def test_site_without_requirements_txt_installs_nothing(
    site: FakeSite,
) -> None:
    """With ``txt`` and no requirements.txt the install is skipped."""
    site.write("pyproject.toml", PYPROJECT_WITH_GROUPS)

    install_deps(LocalRunner(), site.config())

    assert site.pip_installs() == {}


def test_scraper_site_gets_chromium_without_system_packages(
    site: FakeSite,
) -> None:
    """
    A site with apigateway_scraper downloads Chromium, nothing else.

    ``playwright install-deps`` installs system packages with sudo, which
    the deploying user doesn't have: it would wait for a password and
    hang the deploy. The Chromium libraries come with the image.
    """
    site.write("requirements.txt", "apigateway-scraper-python\n")
    site.write("apigateway_scraper.py", "")

    install_deps(LocalRunner(), site.config())

    assert site.playwright_calls() == ["install chromium"]
