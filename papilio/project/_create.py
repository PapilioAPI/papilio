from collections.abc import Sequence
from keyword import iskeyword
from pathlib import Path
from re import fullmatch
from sys import stdlib_module_names

from papilio.agents._install import agent_files
from papilio.apps._files import write_new_files

from ._layout import Layout
from ._manifest import Starter
from ._templates import project_files


def project_names(name: str) -> tuple[str, str]:
    """Return a distribution name and a sibling-safe Python package name."""
    slug = name.replace("_", "-")
    package = name.replace("-", "_")
    if (
        fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", slug) is None
        or iskeyword(package)
        or package in stdlib_module_names
        or package == "papilio"
    ):
        raise ValueError(f"{name!r} is not available as a Python project name.")
    return slug, package


def create_project(
    name: str,
    path: Path | None = None,
    layout: Layout = Layout.MODULAR,
    *,
    agents: Sequence[str] = (),
    api: str = "fastapi",
) -> Path:
    if api not in ("fastapi", "litestar"):
        raise ValueError(f"Unknown API backend: {api}")
    slug, package = project_names(name)
    target = Path(slug) if path is None else path
    target = target.absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Project path already exists: {target}")
    instructions = agent_files(target, layout, agents)
    starter = Starter(slug, package, layout, api)
    changes = project_files(target, starter)
    changes[target / "config.yml"] = changes[target / "config.example.yml"]
    changes.update(instructions)
    write_new_files(changes, new_root=target)
    return target
