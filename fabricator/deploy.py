"""
Module for deploying Python projects using Fabric.

This module provides functionality for deploying Python projects using
Fabric, including deployment steps, lock management, and rollback
mechanisms.

"""
from fabric2 import Connection
from invoke.context import Context
from invoke.exceptions import Failure

from fabricator.config import SiteConfig
from fabricator.exceptions.deployer_exceptions import DeployerException
from fabricator.logger import get_logger
from fabricator.recipes import (
    acquire_lock,
    check_remote,
    cleanup_old_releases,
    collect_static,
    create_backup,
    deploy_to_release_folder,
    discard_failed_release,
    install_deps,
    migrate,
    release_lock,
    restart_services,
    set_writable_dirs,
    shared_files,
    symlink_release_to_current,
    update_code,
    validate_paths,
)
from fabricator.runners import DockerRunner


def deploy_site(
        c: Connection | DockerRunner | Context,
        config: SiteConfig
    ) -> bool:
    """
    Deploy a Python web project using local, Docker, or SSH context.

    This function executes the full deployment pipeline for a Django or
    Python-based project. It handles preparation, code updates, shared
    resources, virtualenv management, database migrations, static files,
    and service restarts. It also ensures safety through locking and
    rollback mechanisms.

    Deployment steps include:

    1. Validating the configuration and that `deploy_path` and
       `backup_path` live inside `sites_root`.
    2. Acquiring a lock to prevent concurrent deployments.
    3. Creating a compressed backup of the current version.
    4. Cloning the repository into a new timestamped release folder.
    5. Cleaning up old releases beyond `max_releases`.
    6. Linking shared files and directories to the new release.
    7. Setting permissions on writable directories.
    8. Installing dependencies in a virtual environment.
    9. Running Django database migrations.
    10. Running Django `collectstatic`.
    11. Updating the `current` symlink to point to the new release.
    12. Restarting services like Gunicorn to apply changes.
    13. Removing the failed release if a failure occurs (going back to
        the previous release if the site already runs it).
    14. Releasing the deployment lock at the end.

    :param c: The Fabric context or connection object. Can be a local
            `Context`, remote `Connection`, or `DockerRunner`.
    :type c: Union[Connection, DockerRunner, Context]

    :param config: Dictionary with all deployment-related settings loaded
                from `sites.yml`, including project name, paths, shared
                files, and service settings.
    :type config: SiteConfig

    A step that fails, either with a ``DeployerException`` or with a
    command that exits with an error (invoke's ``Failure``), stops the
    deploy: the error is logged and the failed release is removed. If
    only the restart of the services fails, the code stays deployed and
    the deploy is reported as failed.

    :return: True if the deploy succeeded, False if it failed.
    :rtype: bool
    """
    # Initialize logger for this site
    logger = get_logger(config['name'])

    host = getattr(c, "host", "local")
    # Log the start of deployment
    msg = f"Starting deployment for '{config['name']}' on '{host}'"
    logger.info(msg)
    lock_id = None
    release_path = None
    original_path = None
    failure: DeployerException | Failure | None = None
    services_restarted = False
    try:
        try:
            # Step 0: Validate the config and that every path stays inside
            # sites_root, before creating or touching anything
            check_remote(c, config)
            validate_paths(c, config)

            # Step 1: Acquire lock to prevent concurrent deployments
            lock_id = acquire_lock(c, config)

            # Step 2: Create a compressed backup of the current state
            create_backup(c, config)

            # Step 3: Clone the repository into a temporary folder
            update_code(c, config)

            # Step 4: Move code into timestamped release folder and update
            # symlink
            original_path = config["deploy_path"]
            config["original_path"] = original_path
            release_path = deploy_to_release_folder(c, config)
            config["deploy_path"] = release_path

            # Step 5: Clean up old releases, keeping only the most recent ones
            max_releases = config.get("max_releases", 5)
            cleanup_old_releases(c, config, keep=max_releases)

            # Step 6: Switch deployment path to the new release folder
            config["deploy_path"] = release_path

            # Step 7: Symlink shared files and folders (e.g., `.env`, `media/`)
            shared_files(c, config)

            # Step 8: Set write permissions on defined folders (e.g., 775)
            set_writable_dirs(c, config)

            # Step 9: Install dependencies inside the virtual environment
            install_deps(c, config)

            # Step 10: Validate and run Django database migrations
            migrate(c, config)

            # Step 11: Run Django's collectstatic to prepare static files
            collect_static(c, config)

            # Step 12: Symlink the release to the current symlink
            symlink_release_to_current(c, config)

            # Step 13: Restart Gunicorn or other services to reflect changes.
            # If they fail the code stays deployed (no rollback), but the
            # deploy is reported as failed so it gets checked.
            services_restarted = restart_services(c, config)
            if services_restarted:
                msg = (
                    f"Deployment for '{config['name']}' completed "
                    f"successfully."
                )
                logger.info(msg)
            else:
                logger.error(
                    "Deployment failed: the code was deployed, but its "
                    "services failed to restart. Not rolled back: check "
                    "the services and run `fab2 restart-site`."
                )

        except (DeployerException, Failure) as e:
            failure = e

        if failure is not None:
            # Log the deployment error. Handled outside the except block
            # to keep logger.error (no traceback in the log), as before.
            logger.error(f"Deployment failed: {failure}")
            if release_path:
                # If the release was created, remove it (going back to
                # the previous release if the site already runs it)
                logger.info("Discarding the failed release...")
                discard_failed_release(c, config, release_path)

    finally:
        # Always release the lock regardless of success or failure
        if lock_id:
            config["deploy_path"] = original_path if (
                original_path
            ) else config["deploy_path"]
            release_lock(c, config, lock_id)

    return failure is None and services_restarted
