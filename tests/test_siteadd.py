"""Checks of ``siteadd.py``, on a temporary ``sites.yml``."""
from pathlib import Path

import pytest
import yaml

import siteadd

DOMAIN = "app.example.com"
REPOSITORY = "git@github.com:example/app.git"


@pytest.fixture
def sites_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    Point ``siteadd`` to a temporary ``sites.yml``.

    :param tmp_path: Temporary folder of the test.
    :type tmp_path: Path

    :param monkeypatch: Pytest's monkeypatch fixture.
    :type monkeypatch: pytest.MonkeyPatch

    :return: Path of the temporary ``sites.yml`` (not created).
    :rtype: Path
    """
    path = tmp_path / "sites.yml"
    monkeypatch.setattr(siteadd, "SITES_FILE", path)
    return path


def test_two_arguments_add_the_site(sites_file: Path) -> None:
    """``./siteadd.py DOMAIN REPOSITORY`` adds the site."""
    assert siteadd.main([DOMAIN, REPOSITORY]) == 0

    sites: object = yaml.safe_load(sites_file.read_text())
    assert sites == {
        DOMAIN: {
            "repository": REPOSITORY,
            "deploy_path": f"/var/www/sites/{DOMAIN}",
            "branch": "main",
            "venv": "venv",
            "runner": "local",
        },
    }


@pytest.mark.parametrize("argv", [[], [DOMAIN], [DOMAIN, REPOSITORY, "x"]])
def test_wrong_number_of_arguments_adds_nothing(
    sites_file: Path,
    argv: list[str],
) -> None:
    """Without exactly two arguments, the usage is shown and nothing added."""
    assert siteadd.main(argv) == 1

    assert not sites_file.exists()


def test_existing_site_is_not_overwritten(sites_file: Path) -> None:
    """Adding a site that exists keeps its configuration."""
    existing = {DOMAIN: {"repository": "git@github.com:example/old.git"}}
    sites_file.write_text(yaml.dump(existing))

    assert siteadd.main([DOMAIN, REPOSITORY]) == 0

    assert yaml.safe_load(sites_file.read_text()) == existing
