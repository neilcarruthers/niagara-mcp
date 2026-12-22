"""Where niagara-mcp keeps its files: config.yaml, data/ (the SQLite databases), logs/, reports/, ontology/.

One place decides, so the server, the poller and the command-line tools always agree. The "home" folder is:

1. the folder in the NIAGARA_MCP_HOME environment variable, if it is set;
2. else the current folder, or the git checkout this package was loaded from, if that folder already holds a
   config.yaml or a data/ folder (this is how a git clone with .bat files has always worked);
3. else a per-user folder: %LOCALAPPDATA%\\niagara-mcp on Windows, ~/Library/Application Support/niagara-mcp on
   macOS, ~/.local/share/niagara-mcp on Linux (whatever platformdirs.user_data_dir gives).

Relative paths inside a config file (paths.db, paths.logs ...) are resolved against the folder holding that
config file, so a config.yaml in the home folder keeps its data there too.
"""

from __future__ import annotations

import os
from importlib import resources
from pathlib import Path

ENV_HOME = "NIAGARA_MCP_HOME"
APP_NAME = "niagara-mcp"

PACKAGE_DIR = Path(__file__).resolve().parent
CHECKOUT_ROOT = PACKAGE_DIR.parent  # the repo folder, when running from a git clone or an editable install


def in_checkout() -> bool:
    """True when this package is loaded from a source checkout (as opposed to site-packages)."""
    return (CHECKOUT_ROOT / "pyproject.toml").is_file() and (CHECKOUT_ROOT / "server.py").is_file()


def _has_site_files(folder: Path) -> bool:
    return (folder / "config.yaml").is_file() or (folder / "data").is_dir()


def user_home() -> Path:
    """The per-user folder used when nothing else applies."""
    from platformdirs import user_data_dir

    return Path(user_data_dir(APP_NAME, appauthor=False))


def home() -> Path:
    """The folder that holds config.yaml, data/, logs/ and reports/ (see the module docstring)."""
    env = os.environ.get(ENV_HOME)
    if env:
        return Path(env).expanduser().resolve()
    try:
        cwd = Path.cwd().resolve()
    except OSError:  # the current folder was deleted
        cwd = None
    if cwd is not None and _has_site_files(cwd):
        return cwd
    if in_checkout() and _has_site_files(CHECKOUT_ROOT):
        return CHECKOUT_ROOT
    return user_home()


def resolve_config(path: str | os.PathLike | None = None) -> Path:
    """The config file to use: `path`, else NIAGARA_MCP_CONFIG, else <home>/config.yaml.

    A file that does not exist but is named like one shipped in the package (config.sim.yaml,
    config.multi.yaml, config.example.yaml) means the shipped copy. That keeps older settings such as
    NIAGARA_MCP_CONFIG=C:\\niagara-mcp\\config.sim.yaml working now that those files live in the package.
    """
    given = path or os.environ.get("NIAGARA_MCP_CONFIG")
    if not given:
        return home() / "config.yaml"
    p = Path(given).expanduser().resolve()
    if not p.exists() and p.name in BUNDLED_CONFIGS and bundled_config_path(p.name).exists():
        return bundled_config_path(p.name)
    return p


def default_config_path() -> Path:
    """NIAGARA_MCP_CONFIG if set, else <home>/config.yaml."""
    return resolve_config(None)


def ontology_path() -> Path:
    """Where the 223P ontology is kept: NIAGARA_MCP_223P_ONTOLOGY, else <home>/ontology/223p.ttl."""
    env = os.environ.get("NIAGARA_MCP_223P_ONTOLOGY")
    return Path(env).expanduser() if env else home() / "ontology" / "223p.ttl"


BUNDLED_CONFIGS = ("config.example.yaml", "config.sim.yaml", "config.multi.yaml", "config.vjace.yaml")


def configs_dir() -> Path:
    """Folder inside the package that holds the shipped config files (example, sim, multi)."""
    return PACKAGE_DIR / "configs"


def is_bundled_config(path: Path) -> bool:
    try:
        return Path(path).resolve().parent == configs_dir().resolve()
    except OSError:
        return False


def read_bundled(name: str) -> str:
    """Text of a file shipped in niagara_mcp/configs (config.example.yaml, config.sim.yaml, config.multi.yaml)."""
    return resources.files("niagara_mcp").joinpath("configs", name).read_text(encoding="utf-8")


def bundled_config_path(name: str) -> Path:
    """Filesystem path of a shipped config file, for NIAGARA_MCP_CONFIG."""
    return configs_dir() / name
