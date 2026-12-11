"""
Module for utility functions.

This module provides utility functions for the fabricator project.

"""
from pathlib import Path
from typing import cast

import yaml

from fabricator.logger import get_logger

# Create a logger for this module
logger = get_logger("utils")

# Path to the shared sites.yml configuration file
SITES_FILE = Path(__file__).resolve().parent.parent / "sites.yml"

def load_sites() -> dict[str, object]:
    """
    Load the sites configuration from a YAML file.

    Parses the YAML configuration defined in the constant ``SITES_FILE``
    and returns a dictionary with the entry of each site, still
    unchecked: ``fabricator.config.site_config`` checks the entry of a
    site when it is used.

    :raises TypeError: If the file is not a mapping of sites.
    :return: Dictionary containing all configured sites.
    :rtype: dict[str, object]
    """
    # Open and parse the YAML file, returning a dictionary
    with SITES_FILE.open() as f:
        data: object = yaml.safe_load(f)

    if not isinstance(data, dict):
        msg = f"{SITES_FILE} must be a mapping of sites."
        raise TypeError(msg)
    return {
        str(site): config
        for site, config in cast('dict[object, object]', data).items()
    }

def print_site_list() -> None:
    """
    Print a list of configured sites and their repository URLs.

    Loads the site configurations from the YAML file and logs each
    site's name along with its associated Git repository URL.

    :raises TypeError: If the entry of a site is not a mapping.
    :return: This function returns nothing.
    :rtype: None
    """
    # Load site configurations from the YAML file
    sites = load_sites()

    # Output a header line for context
    logger.info("Available sites:")

    # Iterate over each site and log its repository URL
    for site, cfg in sites.items():
        if not isinstance(cfg, dict):
            msg = f"The entry of site '{site}' must be a mapping."
            raise TypeError(msg)
        repository = cast('dict[object, object]', cfg)['repository']
        logger.info(f" - {site}: {repository}")
