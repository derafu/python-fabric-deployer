"""
Typed configuration of a site, as read from ``sites.yml``.

YAML gives untyped values, so each site is checked once, when it is
used, and turned into a ``SiteConfig``. The checks accept what the
recipes already work with: a value with an unexpected type raises a
``DeployerException`` that names the key, instead of failing later in
the middle of a deploy. A key set to ``null`` counts as not set, and
keys the deployer doesn't use are ignored.
"""
import re
from typing import Required, TypedDict, cast

from fabricator.exceptions.deployer_exceptions import DeployerException


class SiteConfig(TypedDict, total=False):

    """
    Configuration of one site of ``sites.yml``.

    ``name`` is the site's key in ``sites.yml``. ``original_path`` is
    not read from the file: the deploy sets it to the base
    ``deploy_path`` while ``deploy_path`` points to the new release.
    ``requirements`` says how dependencies are installed: ``txt``
    (``requirements.txt``, the default) or the name of a dependency
    group of ``pyproject.toml``; ``fab2 deploy --requirements``
    overrides it for one deploy.
    """

    name: Required[str]
    deploy_path: Required[str]
    original_path: str
    repository: str
    branch: str
    backup_path: str
    max_backups: int
    max_releases: int
    runner: str
    docker_container: str
    docker_user: str
    host: str
    port: int
    sites_root: str
    venv: str
    python_bin: str
    system_site_packages: bool
    verify_imports: list[str]
    shared_files: list[str]
    shared_dirs: list[str]
    writable_dirs: list[str]
    writable_recursive: bool
    writable_chmod_mode: str
    writable_use_sudo: bool
    requirements: str


# Value of ``requirements`` that installs from ``requirements.txt``.
REQUIREMENTS_TXT = "txt"

# Name of a dependency group (PEP 735): letters, digits, ".", "_" and
# "-", starting and ending with a letter or digit.
_DEPENDENCY_GROUP_RE = re.compile(r"[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?")

# Description of a valid ``requirements`` value, for error messages.
_REQUIREMENTS_EXPECTED = (
    f"'{REQUIREMENTS_TXT}' or the name of a dependency group of "
    f"pyproject.toml (letters, digits, '.', '_' and '-')"
)


def check_requirements(value: str) -> str:
    """
    Check a ``requirements`` value given to ``fab2 deploy``.

    :param value: ``txt`` or the name of a dependency group.
    :type value: str

    :raises DeployerException: If the value is not valid.
    :return: The value.
    :rtype: str
    """
    if not _DEPENDENCY_GROUP_RE.fullmatch(value):
        raise DeployerException(
            f"Invalid requirements '{value}': use {_REQUIREMENTS_EXPECTED}."
        )
    return value


def _invalid(site: str, key: str, expected: str) -> DeployerException:
    """
    Build the error for a key of ``sites.yml`` with an invalid value.

    :param site: Name of the site.
    :type site: str

    :param key: Key with the invalid value.
    :type key: str

    :param expected: Description of the expected value.
    :type expected: str

    :return: Exception to raise.
    :rtype: DeployerException
    """
    return DeployerException(
        f"Invalid configuration for site '{site}': '{key}' must be "
        f"{expected}."
    )


def _as_str(site: str, key: str, value: object) -> str:
    """
    Check a text value.

    :param site: Name of the site.
    :type site: str

    :param key: Key of the value.
    :type key: str

    :param value: Value from ``sites.yml``.
    :type value: object

    :raises DeployerException: If the value is not a string.
    :return: The value.
    :rtype: str
    """
    if not isinstance(value, str):
        raise _invalid(site, key, "a string")
    return value


def _as_text(site: str, key: str, value: object) -> str:
    """
    Check a value that is only used as text in commands.

    YAML reads ``branch: 2024`` or ``writable_chmod_mode: 775`` as
    numbers. They are written into the commands as text, so numbers are
    accepted and converted with ``str()``, which gives the same text.

    :param site: Name of the site.
    :type site: str

    :param key: Key of the value.
    :type key: str

    :param value: Value from ``sites.yml``.
    :type value: object

    :raises DeployerException: If the value is not a string or number.
    :return: The value as text.
    :rtype: str
    """
    if isinstance(value, str):
        return value
    if isinstance(value, int | float):
        return str(value)
    raise _invalid(site, key, "a string or a number")


def _as_int(site: str, key: str, value: object) -> int:
    """
    Check an integer value.

    :param site: Name of the site.
    :type site: str

    :param key: Key of the value.
    :type key: str

    :param value: Value from ``sites.yml``.
    :type value: object

    :raises DeployerException: If the value is not an integer.
    :return: The value.
    :rtype: int
    """
    if not isinstance(value, int):
        raise _invalid(site, key, "an integer")
    return value


def _as_requirements(site: str, value: object) -> str:
    """
    Check the ``requirements`` value of a site.

    :param site: Name of the site.
    :type site: str

    :param value: Value from ``sites.yml``.
    :type value: object

    :raises DeployerException: If it is not ``txt`` nor a valid
        dependency group name.
    :return: The value.
    :rtype: str
    """
    if not (
        isinstance(value, str) and _DEPENDENCY_GROUP_RE.fullmatch(value)
    ):
        raise _invalid(site, "requirements", _REQUIREMENTS_EXPECTED)
    return value


def _as_str_list(site: str, key: str, value: object) -> list[str]:
    """
    Check a list of strings.

    :param site: Name of the site.
    :type site: str

    :param key: Key of the value.
    :type key: str

    :param value: Value from ``sites.yml``.
    :type value: object

    :raises DeployerException: If the value is not a list of strings.
    :return: The list.
    :rtype: list[str]
    """
    if not isinstance(value, list):
        raise _invalid(site, key, "a list of strings")
    items: list[str] = []
    for item in cast('list[object]', value):
        if not isinstance(item, str):
            raise _invalid(site, key, "a list of strings")
        items.append(item)
    return items


def site_config(site: str, raw: object) -> SiteConfig:
    """
    Build the typed configuration of a site from its ``sites.yml`` entry.

    The flags (``system_site_packages``, ``writable_recursive`` and
    ``writable_use_sudo``) keep the meaning they always had: any value
    counts as true or false by its truth value (``bool()``).

    :param site: Name of the site (its key in ``sites.yml``).
    :type site: str

    :param raw: Entry of the site in ``sites.yml``.
    :type raw: object

    :raises DeployerException: If the entry is not a mapping,
        ``deploy_path`` is missing or a value has an invalid type.
    :return: Typed configuration of the site.
    :rtype: SiteConfig
    """
    if not isinstance(raw, dict):
        raise DeployerException(
            f"Invalid configuration for site '{site}': it must be a "
            f"mapping of keys and values."
        )
    values = {
        str(key): value
        for key, value in cast('dict[object, object]', raw).items()
        if value is not None
    }

    if "deploy_path" not in values:
        raise DeployerException(
            f"Invalid configuration for site '{site}': missing required "
            f"key 'deploy_path'."
        )
    config = SiteConfig(
        name=site,
        deploy_path=_as_str(site, "deploy_path", values["deploy_path"]),
    )

    # TypedDict keys must be literals, so each key is set on its own.
    if "repository" in values:
        config["repository"] = _as_str(
            site, "repository", values["repository"]
        )
    if "branch" in values:
        config["branch"] = _as_text(site, "branch", values["branch"])
    if "backup_path" in values:
        config["backup_path"] = _as_str(
            site, "backup_path", values["backup_path"]
        )
    if "max_backups" in values:
        config["max_backups"] = _as_int(
            site, "max_backups", values["max_backups"]
        )
    if "max_releases" in values:
        config["max_releases"] = _as_int(
            site, "max_releases", values["max_releases"]
        )
    if "runner" in values:
        config["runner"] = _as_str(site, "runner", values["runner"])
    if "docker_container" in values:
        config["docker_container"] = _as_str(
            site, "docker_container", values["docker_container"]
        )
    if "docker_user" in values:
        config["docker_user"] = _as_text(
            site, "docker_user", values["docker_user"]
        )
    if "host" in values:
        config["host"] = _as_str(site, "host", values["host"])
    if "port" in values:
        config["port"] = _as_int(site, "port", values["port"])
    if "sites_root" in values:
        config["sites_root"] = _as_str(
            site, "sites_root", values["sites_root"]
        )
    if "venv" in values:
        config["venv"] = _as_str(site, "venv", values["venv"])
    if "python_bin" in values:
        config["python_bin"] = _as_str(
            site, "python_bin", values["python_bin"]
        )
    if "system_site_packages" in values:
        config["system_site_packages"] = bool(
            values["system_site_packages"]
        )
    if "verify_imports" in values:
        config["verify_imports"] = _as_str_list(
            site, "verify_imports", values["verify_imports"]
        )
    if "shared_files" in values:
        config["shared_files"] = _as_str_list(
            site, "shared_files", values["shared_files"]
        )
    if "shared_dirs" in values:
        config["shared_dirs"] = _as_str_list(
            site, "shared_dirs", values["shared_dirs"]
        )
    if "writable_dirs" in values:
        config["writable_dirs"] = _as_str_list(
            site, "writable_dirs", values["writable_dirs"]
        )
    if "writable_recursive" in values:
        config["writable_recursive"] = bool(values["writable_recursive"])
    if "writable_chmod_mode" in values:
        config["writable_chmod_mode"] = _as_text(
            site, "writable_chmod_mode", values["writable_chmod_mode"]
        )
    if "writable_use_sudo" in values:
        config["writable_use_sudo"] = bool(values["writable_use_sudo"])
    if "requirements" in values:
        config["requirements"] = _as_requirements(
            site, values["requirements"]
        )

    return config
