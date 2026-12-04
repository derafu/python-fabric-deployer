
# Derafu: Django Fabric Deployer – Multi-Site Deployment Made Simple

![GitHub last commit](https://img.shields.io/github/last-commit/derafu/python-fabric-deployer/main)
![GitHub code size in bytes](https://img.shields.io/github/languages/code-size/derafu/python-fabric-deployer)
![GitHub issues](https://img.shields.io/github/issues-raw/derafu/python-fabric-deployer)
![CI](https://github.com/derafu/python-fabric-deployer/actions/workflows/ci.yml/badge.svg)


Derafu Deployer is a lightweight deployment system for managing multiple Django sites using Fabric2 . It supports deployment via local, SSH, or Docker runners, and provides key features like automatic backups, shared files/directories management, and per-site configuration.

---

## Features

- **Multi-Runner Support**: Automatically runs tasks locally, via SSH, or inside Docker containers.
- **Logging**: All deployment logs are streamed to console.
- **Backups**: Before each deploy, a `.tar.gz` backup is created and stored with support for limiting how many are kept.
- **Shared Files & Dirs**: Automatically symlinks files and folders like `.env`, `media/`, etc.
- **Writable Dirs**: Configure folders that require specific permissions (e.g., 775).
- **Dynamic Site Detection**: Uses `sites.yml` to configure and deploy any number of Django projects.
- **Versioned Releases**: Each deploy is stored in `releases/YYYYMMDD_HHMMSS_mmm`, keeping history clean and organized.
- **Symlink-Based Switching**: The `current` symlink always points to the latest working release, enabling atomic deployments.
- **Rollback on Failure**: If a deployment fails, the previous version is automatically restored.
- **Manual Rollback**: You can manually trigger a rollback with `fab2 rollback --site=...`.
- **Old Releases Cleanup**: Keeps only the last `N` releases (default: 5) to avoid clutter.
- **Release Locking**: Prevents concurrent deployments using a `.deploy.lock` file.
- **Manual Unlock**: Use `fab2 unlock --site=...` to remove a lock after an interrupted deployment.

---

## Requirements

- Python 3.14+
- Fabric2 3.2
- SSH access to your servers.
- Docker (if using Docker runner)
- Git repositories for your projects.

---

## Installation

```bash
pip install .
```

For development (creates `venv/` with the lint and type checking tools):

```bash
make install-dev
make test    # pytest
make check   # ruff + mypy (strict) + pyright (strict) + pytest
```

**Note:** The tool is designed to be used standalone, not inside other project.

---

## Project Structure

```
.
├── LICENSE                       # License file
├── README.md                     # Project documentation
├── fabfile.py                    # Entry point for Fabric tasks (e.g., deploy, rollback)
├── Makefile                      # Development tasks (install-dev, lint, typecheck, check)
├── pyproject.toml                # Project metadata, dependencies and tool configuration
├── siteadd.py                    # Script to add new site entries to `sites.yml`
├── sites-dist.yml                # Example configuration file (template)
├── sites.yml                     # Main configuration file with all project deployments
├── typings/                      # Type stubs for dependencies without types (fabric2)
├── tests/                        # Tests (pytest), run with `make test`
├── fabricator/                   # Core deployment logic and utilities
│   ├── __init__.py               # Marks fabricator as a Python package
│   ├── config.py                 # Typed site configuration (checks each site of sites.yml)
│   ├── deploy.py                 # Main orchestrator for deploying sites
│   ├── logger.py                 # Logging utilities (console output + formatting)
│   ├── recipes.py                # Reusable deployment steps (migrate, restart, etc.)
│   ├── runners.py                # Abstracts local, SSH, and Docker command execution
│   ├── utils.py                  # Utility functions (load_sites, print_site_list)
│   └── exceptions/              # Custom exception handling (e.g., deploy failures)
│       ├── __init__.py           # Package initializer for exceptions
│       └── deployer_exceptions.py # Custom exception classes for deployment errors
```

---

## Configuration

The main configuration is stored in `sites.yml`, based on `sites-dist.yml`. Each key represents a site.

---

## Sites Configuration

Edit the sites.yml file located in the fabricator/ directory to configure your websites.

Each key represents a domain name (e.g., app.example.com). The value can be:

- A dictionary with detailed configuration options.

Example:

```yaml
app.example.com:
  repository: git@github.com:example/example.git
  branch: master
  deploy_path: /var/www/sites/app.example.com
  venv: .venv
  runner: docker
  docker_container: my-container
  docker_user: admin
  backup_path: /var/www/sites/backuplocal
  max_backups: 5
  shared_files:
    - .env
  shared_dirs:
    - media
  writable_dirs:
    - media
```
For simple configurations you can use:

```shell
./siteadd.py app.example.com git@github.com:example/example.git
```
---

## Available Configuration Options

| Key              | Required | Default         | Description                                                |
|------------------|----------|-----------------|------------------------------------------------------------|
| `repository`     | Yes      | —               | Git repository to clone                                    |
| `branch`         | No       | `master`        | Branch to deploy                                           |
| `deploy_path`    | Yes      | —               | Path where the site will be deployed                       |
| `venv`           | No       | `.venv`         | Virtualenv directory name                                  |
| `runner`         | No       | `local`         | Can be `local`, `docker`, or `ssh`                         |
| `docker_container` | Cond. | —               | Required if runner is `docker`                             |
| `docker_user`    | No       | `admin`         | User to run Docker commands as (avoid `root`: it leaves root-owned files that later deploys can't touch) |
| `sites_root`     | No       | `/var/www/sites` | `deploy_path` and `backup_path` must be inside it (symlinks resolved on the target), or the deploy is aborted |
| `backup_path`    | Yes      | —               | Where to store backups (must be defined)                   |
| `max_backups`    | No       | `5`             | How many backups to keep                                   |
| `shared_files`   | No       | `[]`            | List of files to symlink after each deploy                 |
| `shared_dirs`    | No       | `[]`            | List of directories to symlink after each deploy           |
| `writable_dirs`  | No       | `[]`            | Directories to make writable (chmod 775, etc.)             |
| `writable_chmod_mode` | No  | `775`           | Mode applied to `writable_dirs`                            |
| `writable_recursive` | No   | `false`         | Apply the mode recursively                                 |
| `python_bin`     | No       | `python3`       | Interpreter used to create the virtualenv                   |
| `system_site_packages` | No | `false`      | Create the virtualenv with `--system-site-packages`         |
| `verify_imports` | No       | `[]`            | Modules that must import after installing dependencies      |
| `requirements`   | No       | `txt`           | How to install dependencies: `txt` (`requirements.txt`) or a dependency group of `pyproject.toml`, such as `app` (`pip install --group app`, pip 25.1+) |

### System packages (embedded PHP / phpy)

A virtualenv is isolated from the interpreter of the system, so a
package that cannot come from PyPI is invisible to the site. That is the
case of `phpy`, which requires a PHP built with `--enable-embed` and is
installed in the interpreter of the system: a site that uses
`derafu-backbone-bridge` needs `system_site_packages: true` to reach it.

```yaml
app.example.com:
  repository: git@github.com:example/example.git
  deploy_path: /var/www/sites/app.example.com
  python_bin: python3.14
  system_site_packages: true
  verify_imports:
    - phpy
    - derafu_backbone_bridge
```

An existing virtualenv keeps the configuration it was created with, so
enabling the option on a site that was already deployed rewrites its
`pyvenv.cfg` on the next deploy, without touching its packages.

`verify_imports` runs right after `pip install`: a module that cannot be
imported fails the deploy and rolls back, instead of leaving a site that
only breaks when a request needs it.

---


## Usage

### List Available Sites

To see all configured sites:

```bash
fab2 list-sites
```

---

### Deploy a Single Site (Local)

Default runner is `local`, so this will deploy locally:

```bash
fab2 deploy --site=app.example.com
```

`--requirements` changes, for that deploy only, how dependencies are
installed (it overrides `requirements` in `sites.yml`):

```bash
fab2 deploy --site=app.example.com --requirements=app   # pyproject.toml group "app"
fab2 deploy --site=app.example.com --requirements=txt   # requirements.txt
```

---

### Deploy a Single Site (Docker)

Specify the site which has `"runner: docker"` in `sites.yml`:

```bash
fab2 deploy --site=app.example.com
```

You can also define the Docker container and user in the site config:

```yaml
app.example.com:
  runner: docker
  docker_container: my-container
  docker_user: admin
```

---

### Deploy a Single Site (Remote via SSH)

When `"runner: ssh"` is configured in `sites.yml`, the deploy will be done over SSH:

```yaml
app.example.com:
  runner: ssh
  host: 192.168.1.99
  user: deployer
```

You can override the SSH connection with environment variables:

```bash
DEPLOYER_HOST=192.168.1.99 fab2 deploy --site=app.example.com
```

Or also set user and port:

```bash
DEPLOYER_HOST=192.168.1.99 DEPLOYER_USER=admin DEPLOYER_PORT=22 fab2 deploy --site=app.example.com
```

---

### Deploy All Sites

Deploy all sites defined in `sites.yml`, one by one:

```bash
fab2 deploy-all
```

You can also deploy all sites remotely by using environment variables:

```bash
DEPLOYER_HOST=192.168.1.99 DEPLOYER_USER=admin fab2 deploy-all
```

Or limit to a specific runner (e.g., local only):

```bash
fab2 deploy-all --runner=local
```

### Rollback (Automatic and Manual)

#### Automatic Rollback on Failure

If a deployment fails during a step (a command that exits with an error, like `git clone`, `pip install`, migrations or `collectstatic`, or a check of the deployer), the system will **automatically rollback** to the previous release. This prevents broken sites from going live.

A task that fails ends with exit code 1, so callers like Ansible see the failure: a failed deploy, a site missing from `sites.yml` or with an invalid configuration, a rollback without a previous release, or a failed restart. The `*-all` tasks go through every site first and then exit with code 1, listing the sites that failed.

#### Manual Rollback

You can manually revert to the last successful release at any time using:

```bash
fab2 rollback --site=app.example.com
```

This will:

- Restore the last valid release from `releases/`
- Update the `current` symlink
- Restart Gunicorn or the appropriate service

### Rollback All Sites

```bash
fab2 rollback-all
```

### Unlock a Stuck Deployment

If a deployment was interrupted and the `.deploy.lock` file wasn't removed:

```bash
fab2 unlock --site=app.example.com
```

This forcibly removes the lock file and allows future deploys.

### Unlock All Sites

Force unlock for all sites at once (use with caution):

```bash
fab2 unlock-all
```

---


## Deployment Process

The deployer never uses `sudo`: every command runs as the deploying user,
who must own `deploy_path` (or be able to create it inside `sites_root`).
The option `writable_use_sudo` was removed and is ignored if present.

For each site, the deployment process performs the following steps:

1. **Check Config and Paths**: Validates the required keys and that `deploy_path` and `backup_path` are inside `sites_root`.
2. **Acquire Lock**: Prevents concurrent deployments by atomically creating a `.deploy.lock` file. If the site is already locked, the deploy is aborted.
3. **Create Backup**: Compresses current state before deploying.
4. **Update Code**: Clones Git repository into a temporary folder.
5. **Versioned Release Folder**: Moves code into `releases/YYYYMMDD_HHMMSS_mmm/` and updates the `current` symlink.
6. **Cleanup Old Releases**: Keeps only the latest `N` releases (configurable).
7. **Shared Files/Dirs**: Links shared files and directories (e.g., `.env`, `media/`) from `shared/`, creating them if missing. A file or folder of the repository with the same name moves to `shared/` only if `shared/` has none: the shared copy (the site's data) is never overwritten.
8. **Writable Dirs**: Applies proper permissions to specified folders.
9. **Install Deps**: Installs Python dependencies in a virtualenv, as the site's `requirements` says (or `--requirements` for one deploy): `txt`, the default, installs `requirements.txt` (skipped with a warning if the site has none); the name of a dependency group of `pyproject.toml`, such as `app`, installs it with `pip install --group app` (pip 25.1+), without installing the site as a package.
10. **Validate Migrations**: Runs `python manage.py migrate --plan` to ensure migrations won't fail.
11. **Migrate**: Applies Django database migrations, then runs `manage.py db_seed` if the site has that command (a failing `db_seed` fails the deploy; a site without it skips it with a warning).
12. **Collect Static**: Gathers static assets with `collectstatic`.
13. **Restart Services**: Reloads services like Gunicorn via socket or process restart.
14. **Rollback on Failure**: If a step fails, the system rolls back to the previous working release and `fab2` exits with code 1.
15. **Release Lock**: Always removes the `.deploy.lock` file at the end of the process.
16. **Logging**: Logs are streamed to console.

---

## Customization

You can customize the following behaviors in `recipes.py`:

- How backups are made.
- How services are restarted.
- How static files and dependencies are handled.

---

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request. For major changes, please open an issue first to discuss what you would like to change.

## License

This package is open-sourced software licensed under the [MIT license](https://opensource.org/licenses/MIT).
