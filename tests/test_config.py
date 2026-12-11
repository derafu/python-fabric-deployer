"""Checks of the site configuration read from ``sites.yml``."""
import pytest

from fabricator.config import site_config
from fabricator.exceptions.deployer_exceptions import DeployerException

SITE = "app.example.com"
DEPLOY_PATH = "/var/www/sites/app.example.com"


def test_minimal_site_gets_its_name() -> None:
    """The site's key in ``sites.yml`` becomes its ``name``."""
    config = site_config(SITE, {"deploy_path": DEPLOY_PATH})

    assert config == {"name": SITE, "deploy_path": DEPLOY_PATH}


def test_missing_deploy_path_is_rejected() -> None:
    """Every recipe works inside ``deploy_path``: it is required."""
    with pytest.raises(DeployerException, match="deploy_path"):
        site_config(SITE, {"repository": "git@example.com:a/b.git"})


def test_entry_that_is_not_a_mapping_is_rejected() -> None:
    """A site written as a plain value can't be deployed."""
    with pytest.raises(DeployerException, match="mapping"):
        site_config(SITE, "app.example.com")


def test_numbers_used_as_text_are_accepted() -> None:
    """
    Values YAML reads as numbers keep working as text.

    ``branch: 2024``, ``docker_user: 1000`` (a uid) and
    ``writable_chmod_mode: 775`` are written into commands, so they must
    give the same text as before.
    """
    config = site_config(SITE, {
        "deploy_path": DEPLOY_PATH,
        "branch": 2024,
        "docker_user": 1000,
        "writable_chmod_mode": 775,
    })

    assert config.get("branch") == "2024"
    assert config.get("docker_user") == "1000"
    assert config.get("writable_chmod_mode") == "775"


def test_null_value_counts_as_not_set() -> None:
    """``backup_path:`` with no value means no backups, as before."""
    config = site_config(SITE, {
        "deploy_path": DEPLOY_PATH,
        "backup_path": None,
        "shared_files": None,
    })

    assert "backup_path" not in config
    assert "shared_files" not in config


def test_flags_keep_their_truth_value() -> None:
    """Flags count as true or false by ``bool()``, as they always did."""
    config = site_config(SITE, {
        "deploy_path": DEPLOY_PATH,
        "system_site_packages": "yes",
        "writable_recursive": 0,
    })

    assert config.get("system_site_packages") is True
    assert config.get("writable_recursive") is False


@pytest.mark.parametrize("requirements", ["txt", "app", "prod.web-1"])
def test_requirements_accepts_txt_or_a_group(requirements: str) -> None:
    """``requirements`` is ``txt`` or the name of a dependency group."""
    config = site_config(SITE, {
        "deploy_path": DEPLOY_PATH,
        "requirements": requirements,
    })

    assert config.get("requirements") == requirements


def test_unknown_keys_are_ignored() -> None:
    """Keys the deployer doesn't use don't break the site."""
    config = site_config(SITE, {
        "deploy_path": DEPLOY_PATH,
        "comment": "not used",
    })

    assert "comment" not in config


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("deploy_path", 5),
        ("max_releases", "3"),
        ("port", "22"),
        ("shared_files", "env"),
        ("verify_imports", ["phpy", 1]),
        ("branch", ["main"]),
        ("requirements", "app; rm -rf /"),
        ("requirements", 5),
    ],
)
def test_values_with_a_wrong_type_are_rejected(
    key: str,
    value: object,
) -> None:
    """A value that would break a deploy is rejected naming its key."""
    raw: dict[str, object] = {"deploy_path": DEPLOY_PATH, key: value}

    with pytest.raises(DeployerException, match=f"'{key}'"):
        site_config(SITE, raw)
