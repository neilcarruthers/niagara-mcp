"""Offline checks for the home-folder rule (niagara_mcp/paths.py), shipped files and the registered server entry.

    python tests/test_paths.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from importlib import resources
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from niagara_mcp import config, paths, vendors  # noqa: E402
from niagara_mcp import niagara_setup as ns  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def same(a: Path, b: Path) -> bool:
    return Path(a).resolve() == Path(b).resolve()


KEYS = (paths.ENV_HOME, "NIAGARA_MCP_CONFIG", "NIAGARA_MCP_223P_ONTOLOGY")
saved_env = {k: os.environ.pop(k, None) for k in KEYS}
saved_cwd = Path.cwd()
saved_root = paths.CHECKOUT_ROOT
tmp = Path(tempfile.mkdtemp(prefix="niagara_paths_")).resolve()


def fake_checkout(name: str, *, marked: bool = True) -> Path:
    d = tmp / name
    d.mkdir()
    if marked:
        (d / "pyproject.toml").write_text("")
        (d / "server.py").write_text("")
    return d


try:
    print("home folder rule")
    elsewhere = tmp / "elsewhere"
    elsewhere.mkdir()
    clone = fake_checkout("clone")
    paths.CHECKOUT_ROOT = clone
    os.chdir(elsewhere)
    check(same(paths.home(), paths.user_home()), "nothing around: per-user folder", str(paths.home()))
    check("niagara-mcp" in str(paths.user_home()), "per-user folder is named niagara-mcp", str(paths.user_home()))

    (clone / "config.yaml").write_text("")
    check(same(paths.home(), clone), "checkout with config.yaml: the checkout")
    (clone / "config.yaml").unlink()
    (clone / "data").mkdir()
    check(same(paths.home(), clone), "checkout with data/: the checkout")
    (clone / "data").rmdir()
    check(same(paths.home(), paths.user_home()), "checkout with neither: per-user folder")

    site_pkgs = fake_checkout("site-packages", marked=False)  # no pyproject.toml / server.py: an installed copy
    (site_pkgs / "data").mkdir()
    paths.CHECKOUT_ROOT = site_pkgs
    check(not paths.in_checkout() and same(paths.home(), paths.user_home()),
          "a data/ folder beside an installed package is ignored")
    paths.CHECKOUT_ROOT = clone

    work = tmp / "work"
    work.mkdir()
    (work / "config.yaml").write_text("")
    os.chdir(work)
    (clone / "config.yaml").write_text("")
    check(same(paths.home(), work), "current folder with config.yaml wins over the checkout")
    (work / "config.yaml").unlink()
    (work / "data").mkdir()
    check(same(paths.home(), work), "current folder with data/ is used")

    chosen = tmp / "chosen"
    os.environ[paths.ENV_HOME] = str(chosen)
    check(same(paths.home(), chosen), "NIAGARA_MCP_HOME beats everything")
    check(same(paths.default_config_path(), chosen / "config.yaml"), "default config is <home>/config.yaml")
    del os.environ[paths.ENV_HOME]

    print("config and ontology paths")
    os.environ["NIAGARA_MCP_CONFIG"] = str(tmp / "other.yaml")
    check(same(paths.default_config_path(), tmp / "other.yaml"), "NIAGARA_MCP_CONFIG beats the home folder")
    del os.environ["NIAGARA_MCP_CONFIG"]
    os.environ[paths.ENV_HOME] = str(chosen)
    check(same(paths.ontology_path(), chosen / "ontology" / "223p.ttl"), "ontology default is under the home folder")
    os.environ["NIAGARA_MCP_223P_ONTOLOGY"] = str(tmp / "x.ttl")
    check(same(paths.ontology_path(), tmp / "x.ttl"), "NIAGARA_MCP_223P_ONTOLOGY overrides it")
    del os.environ["NIAGARA_MCP_223P_ONTOLOGY"]

    print("shipped files")
    for name in paths.BUNDLED_CONFIGS:
        check(bool(paths.read_bundled(name).strip()), f"{name} ships in the package")
    old_style = tmp / "gone" / "config.sim.yaml"  # an old NIAGARA_MCP_CONFIG that no longer exists
    check(same(paths.resolve_config(old_style), paths.bundled_config_path("config.sim.yaml")),
          "a missing config.sim.yaml means the shipped one")
    check(same(paths.resolve_config(tmp / "gone" / "mine.yaml"), tmp / "gone" / "mine.yaml"), "other missing files stay as given")
    cfg = config.load_config(paths.bundled_config_path("config.sim.yaml"))
    check(same(cfg.root, chosen), "a shipped config keeps its data in the home folder", str(cfg.root))
    check(same(cfg.db_path, chosen / "data" / "sim.db"), "so its database is <home>/data/sim.db", str(cfg.db_path))
    mine = tmp / "mine"
    mine.mkdir()
    (mine / "config.yaml").write_text(paths.read_bundled("config.sim.yaml"))
    check(same(config.load_config(mine / "config.yaml").db_path, mine / "data" / "sim.db"),
          "your own config keeps its data beside itself")
    guides = resources.files("niagara_mcp.vendors").joinpath("guides")
    names = sorted(p.name for p in guides.iterdir() if p.name.endswith(".md"))
    check(len(names) >= 12, "vendor guides ship in the package", str(names))
    check(all(vendors.guide_sections(p[:-3]) for p in names), "every guide loads and splits into sections")
    check(len(vendors.registry()) >= 12, "every vendor bolt-on is found", str(sorted(vendors.registry())))

    print("registered server entry")
    paths.CHECKOUT_ROOT = clone
    e = ns.server_entry(chosen / "config.yaml")
    check(e["args"] == [str(clone / "server.py")] and "env" not in e, "git clone: python + server.py, no env", str(e))
    paths.CHECKOUT_ROOT = site_pkgs
    e = ns.server_entry(chosen / "config.yaml")
    check(e["command"].endswith(("niagara-mcp", "niagara-mcp.exe")) or e["args"] == ["-m", "niagara_mcp"],
          "installed: the niagara-mcp command", str(e))
    check(e.get("env") == {paths.ENV_HOME: str(chosen)}, "installed with NIAGARA_MCP_HOME set: it is passed on", str(e))
    e = ns.server_entry(tmp / "other.yaml")
    check(e["env"].get("NIAGARA_MCP_CONFIG") == str((tmp / "other.yaml").resolve()), "installed: another config is passed on")
finally:
    paths.CHECKOUT_ROOT = saved_root
    os.chdir(saved_cwd)
    for k, v in saved_env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)
