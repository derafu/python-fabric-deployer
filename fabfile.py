#!/usr/bin/env python3

"""
Fabric file for deploying Python projects.

This file defines a set of tasks that can be used to deploy Python projects
using Fabric. It includes functionality for deploying individual projects,

"""

import os

from fabric2 import Connection, task
from invoke.collection import Collection
from invoke.context import Context
from invoke.exceptions import Exit

from fabricator.config import SiteConfig, check_requirements, site_config
from fabricator.deploy import deploy_site
from fabricator.exceptions.deployer_exceptions import DeployerException
from fabricator.logger import get_logger
from fabricator.recipes import (
    release_lock,
    restart_services,
    rollback_to_previous_release,
    validate_paths,
)
from fabricator.runners import DockerRunner
from fabricator.utils import load_sites, print_site_list


def _site_config_or_error(
    sites: dict[str, object],
    site: str
) -> SiteConfig | DeployerException:
    """
    Check the configuration of a site, returning the error if invalid.

    The tasks log the error and skip the site, as they do when a site is
    not found, so the error is returned instead of raised.

    :param sites: Sites loaded from ``sites.yml``.
    :type sites: dict[str, object]

    :param site: Name of a site that exists in ``sites``.
    :type site: str

    :return: Typed configuration of the site, or the error.
    :rtype: Union[SiteConfig, DeployerException]
    """
    try:
        config = site_config(site, sites[site])
    except DeployerException as e:
        return e
    return config


def _requirements_or_error(value: str) -> str | DeployerException:
    """
    Check a ``--requirements`` value, returning the error if invalid.

    :param value: ``txt`` or the name of a dependency group.
    :type value: str

    :return: The value, or the error.
    :rtype: Union[str, DeployerException]
    """
    try:
        requirements = check_requirements(value)
    except DeployerException as e:
        return e
    return requirements


def _paths_error(
    c: Connection | DockerRunner | Context,
    config: SiteConfig
) -> DeployerException | None:
    """
    Check that the paths of a site are inside its sites root.

    :param c: Fabric connection or context object.
    :type c: Union[Connection, DockerRunner, Context]

    :param config: Site configuration.
    :type config: SiteConfig

    :return: The error if a path is outside the sites root, else None.
    :rtype: Optional[DeployerException]
    """
    try:
        validate_paths(c, config)
    except DeployerException as e:
        return e
    return None


def get_connection(
    fallback_connection: Connection | DockerRunner | Context,
    config: SiteConfig | None = None
) -> Connection | DockerRunner | Context:
    """
    Resolve the appropriate connection object for the site.

    Selects the correct runner based on environment variables,
    Docker settings, or host definitions. Priority order:

    1. Environment variables: ``DEPLOYER_HOST``, ``DEPLOYER_USER``,
    ``DEPLOYER_PORT``
    2. Docker runner (if ``runner: docker`` is set in config)
    3. SSH host/port defined in config
    4. Fallback connection
    5. Default to local context

    :param fallback_connection: Default local or remote runner.
    :type fallback_connection: Union[Connection, DockerRunner, Context]

    :param config: Optional site config loaded from YAML.
    :type config: SiteConfig or None

    :raises DeployerException: If ``runner`` is ``docker`` and
        ``docker_container`` is not set.

    :return: A connection object suitable for deployment.
    :rtype: Union[Connection, DockerRunner, Context]
    """
    # 1. If environment variable is set, override all
    host = os.getenv("DEPLOYER_HOST")
    user = os.getenv("DEPLOYER_USER")
    port = os.getenv("DEPLOYER_PORT")
    if host:
        return Connection(
            host=host,
            user=user or None,
            port=int(port) if port else 22
        )

    # 2. If Docker runner is configured
    if config and config.get("runner") == "docker":
        container = config.get("docker_container")
        if not container:
            msg = "Missing 'docker_container' for Docker-based runner."
            raise DeployerException(msg)
        # Default to the non-root site owner: running as root would leave
        # root-owned files that later (sudo-less) deploys can't touch.
        docker_user = config.get("docker_user", "admin")
        return DockerRunner(
            container_name=container,
            inner_runner=Context(),
            user=docker_user
        )

    # 3. If host is defined in config and not already remote
    if (
        config
        and "host" in config
        and getattr(fallback_connection, "host", "localhost") == "localhost"
    ):
        return Connection(
            host=config["host"],
            port=config.get("port", 22)
        )

    # 4. Fallback to local context if no remote host is detected
    if getattr(fallback_connection, "host", "localhost") == "localhost":
        return Context()

    # 5. Default fallback
    return fallback_connection

def _fail_if_any(failed: list[str]) -> None:
    """
    End the task with exit code 1 if any site failed.

    :param failed: Names of the sites that failed.
    :type failed: list[str]

    :raises Exit: With code 1 if ``failed`` is not empty.
    """
    if failed:
        raise Exit(message=f"Failed sites: {', '.join(failed)}", code=1)

@task(help={
    "site": "Name of the site to deploy",
    "requirements": (
        "How to install dependencies for this deploy: 'txt' "
        "(requirements.txt) or a dependency group of pyproject.toml "
        "(e.g. 'app'). Overrides 'requirements' in sites.yml"
    ),
})
def deploy(
    c: Connection | DockerRunner | Context,
    site: str,
    requirements: str = "",
) -> None:
    """
    Deploy a single site defined in the configuration file.

    Loads site-specific configuration, resolves the proper connection
    (local, Docker, or SSH), and runs the full deployment process.

    :param c: Fabric connection or context object.
    :type c: Union[Connection, DockerRunner, Context]

    :param site: Name of the site as defined in ``sites.yml``.
    :type site: str

    :param requirements: How to install dependencies for this deploy
        (``--requirements=app`` or ``--requirements=txt``). Without it,
        the site's ``requirements`` in ``sites.yml`` is used (default
        ``txt``).
    :type requirements: str

    :raises Exit: With code 1 if the site is missing or invalid, the
        ``--requirements`` value is invalid, or the deploy fails (so
        callers like Ansible see the failure).
    """
    # Load all site definitions from the YAML config
    sites = load_sites()

    # Initialize logger for the given site
    logger = get_logger(site)

    # Abort if the requested site does not exist in config
    if site not in sites:
        logger.error(f"Site '{site}' not found in sites.yml")
        raise Exit(code=1)

    # Load config and set the site name explicitly (checked)
    config = _site_config_or_error(sites, site)
    if isinstance(config, DeployerException):
        logger.error(str(config))
        raise Exit(code=1)

    # How to install dependencies, overriding sites.yml (checked)
    if requirements:
        checked = _requirements_or_error(requirements)
        if isinstance(checked, DeployerException):
            logger.error(str(checked))
            raise Exit(code=1)
        config["requirements"] = checked

    # Resolve connection using environment vars if present
    c = get_connection(c, config = config)

    if not deploy_site(c, config):
        raise Exit(code=1)

@task
def deploy_all(c: Connection | DockerRunner | Context) -> None:
    """
    Deploy all sites listed in the configuration file.

    Iterates through all entries in ``sites.yml`` and runs the
    deployment pipeline for each one sequentially. A site that fails
    doesn't stop the others.

    :param c: Fabric connection or context object.
    :type c: Union[Connection, DockerRunner, Context]

    :raises Exit: With code 1, after trying every site, if any failed.
    """
    # Load all site definitions
    sites = load_sites()
    failed: list[str] = []

    # Deploy each site iteratively
    for site in sites:
        logger = get_logger(site)
        config = _site_config_or_error(sites, site)
        if isinstance(config, DeployerException):
            logger.error(str(config))
            failed.append(site)
            continue
        # Use remote connection if available from environment
        c = get_connection(c, config = config)
        logger.info(f"Deploying site: {site}")
        if not deploy_site(c, config):
            failed.append(site)

    _fail_if_any(failed)

@task
def list_sites(_c: Connection | DockerRunner | Context) -> None:
    """
    Display all configured sites and their repository URLs.

    Loads site data from ``sites.yml`` and prints the site name
    alongside its associated Git repository.

    :param _c: Fabric connection or context object (unused).
    :type _c: Union[Connection, DockerRunner, Context]
    """
    # Print table of available site names
    print_site_list()

@task(help={"site": "Name of the site to rollback"})
def rollback(c: Connection | DockerRunner | Context, site: str) -> None:
    """
    Rollback a site to the previous release.

    Identifies the most recent backup release and reverts to it.

    :param c: Fabric connection or context object.
    :type c: Union[Connection, DockerRunner, Context]

    :param site: Name of the site to rollback.
    :type site: str

    :raises Exit: With code 1 if the site is missing or invalid, its
        paths are outside ``sites_root`` or there is no previous release.
    """
    # Initialize logger
    logger = get_logger(site)

    # Load site definitions
    sites = load_sites()

    # Exit if the site doesn't exist
    if site not in sites:
        logger.error(f"Site '{site}' not found in sites.yml.")
        raise Exit(code=1)

    # Extract config and set site name (checked)
    config = _site_config_or_error(sites, site)
    if isinstance(config, DeployerException):
        logger.error(str(config))
        raise Exit(code=1)

    # Resolve connection using environment vars if present
    c = get_connection(c, config = config)
    # Log and execute rollback (only on paths inside sites_root)
    logger.info(f"Rolling back site: {site}")
    error = _paths_error(c, config)
    if error is not None:
        logger.error(f"Rollback aborted: {error}")
        raise Exit(code=1)
    if not rollback_to_previous_release(c, config):
        raise Exit(code=1)

@task
def rollback_all(c: Connection | DockerRunner | Context) -> None:
    """
    Rollback all sites to their previous releases.

    Iterates through all configured sites and performs a rollback
    to their last known good deployment.

    :param c: Fabric connection or context object.
    :type c: Union[Connection, DockerRunner, Context]

    :raises Exit: With code 1, after trying every site, if any failed.
    """
    # Load all site configs
    sites = load_sites()
    failed: list[str] = []

    # Apply rollback to each one
    for site in sites:
        logger = get_logger(site)
        config = _site_config_or_error(sites, site)
        if isinstance(config, DeployerException):
            logger.error(str(config))
            failed.append(site)
            continue
        # Resolve connection using environment vars if present
        c = get_connection(c, config = config)
        logger.info(f"Rolling back site: {site}")
        error = _paths_error(c, config)
        if error is not None:
            logger.error(f"Rollback aborted: {error}")
            failed.append(site)
            continue
        if not rollback_to_previous_release(c, config):
            failed.append(site)

    _fail_if_any(failed)

@task(help={"site": "Name of the site to unlock"})
def unlock(c: Connection | DockerRunner | Context, site: str) -> None:
    """
    Force-remove the deployment lock for a specific site.

    Useful when a previous deployment was interrupted and the
    lock wasn't released.

    :param c: Fabric connection or context object.
    :type c: Union[Connection, DockerRunner, Context]

    :param site: Name of the site to unlock.
    :type site: str

    :raises Exit: With code 1 if the site is missing or invalid.
    """
    # Initialize logger
    logger = get_logger(site)

    # Load available sites
    sites = load_sites()

    # Validate site presence
    if site not in sites:
        logger.error(f"Site '{site}' not found in sites.yml.")
        raise Exit(code=1)

    # Set site name and perform unlock (checked)
    config = _site_config_or_error(sites, site)
    if isinstance(config, DeployerException):
        logger.error(str(config))
        raise Exit(code=1)

    # Resolve connection using environment vars if present
    c = get_connection(c, config = config)

    logger.info(f"Unlocking site: {site}")
    release_lock(c, config, force=True)

@task
def unlock_all(c: Connection | DockerRunner | Context) -> None:
    """
    Remove lock files for all sites defined in ``sites.yml``.

    Useful when recovering from interrupted deploys or rollbacks.

    :param c: Fabric connection or context object.
    :type c: Union[Connection, DockerRunner, Context]

    :raises Exit: With code 1, after trying every site, if any site's
        configuration is invalid.
    """
    # Load site configurations
    sites = load_sites()
    failed: list[str] = []

    # Unlock each one using force
    for site in sites:
        logger = get_logger(site)
        config = _site_config_or_error(sites, site)
        if isinstance(config, DeployerException):
            logger.error(str(config))
            failed.append(site)
            continue
        # Resolve connection if needed
        c = get_connection(c, config = config)
        logger.info(f"Unlocking site: {site}")
        release_lock(c, config, force=True)

    _fail_if_any(failed)

@task(help={"site": "Name of the site to restart"})
def restart_site(c: Connection | DockerRunner | Context, site: str) -> None:
    """
    Restart a single site defined in the configuration file.

    Loads site-specific configuration, resolves the proper connection
    (local, Docker, or SSH), and restarts the site's services.

    :param c: Fabric connection or context object.
    :type c: Union[Connection, DockerRunner, Context]

    :param site: Name of the site as defined in ``sites.yml``.
    :type site: str

    :raises Exit: With code 1 if the site is missing or invalid, or if
        the restart fails.
    """
    # Load all site definitions from the YAML config
    sites = load_sites()

    # Initialize logger for the given site
    logger = get_logger(site)

    # Abort if the requested site does not exist in config
    if site not in sites:
        logger.error(f"Site '{site}' not found in sites.yml")
        raise Exit(code=1)

    # Load config and set the site name explicitly (checked)
    config = _site_config_or_error(sites, site)
    if isinstance(config, DeployerException):
        logger.error(str(config))
        raise Exit(code=1)

    # Resolve connection using environment vars if present
    c = get_connection(c, config = config)

    if not restart_services(c, config):
        raise Exit(code=1)

@task
def restart_all(c: Connection | DockerRunner | Context) -> None:
    """
    Restart all sites listed in the configuration file.

    Iterates through all entries in ``sites.yml`` and restarts the
    services of each one sequentially.

    :param c: Fabric connection or context object.
    :type c: Union[Connection, DockerRunner, Context]

    :raises Exit: With code 1, after trying every site, if any failed.
    """
    # Load all site definitions
    sites = load_sites()
    failed: list[str] = []

    # Restart each site iteratively
    for site in sites:
        logger = get_logger(site)
        config = _site_config_or_error(sites, site)
        if isinstance(config, DeployerException):
            logger.error(str(config))
            failed.append(site)
            continue
        # Use remote connection if available from environment
        c = get_connection(c, config = config)
        logger.info(f"Restarting site: {site}")
        if not restart_services(c, config):
            failed.append(site)

    _fail_if_any(failed)

# This line exposes the tasks to the Fabric CLI (`fab2 ...`)
ns = Collection(
    deploy,
    deploy_all,
    list_sites,
    rollback,
    rollback_all,
    unlock,
    unlock_all,
    restart_site,
    restart_all
)
