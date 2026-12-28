from pathlib import Path

from .._internal._names import names
from ..project._manifest import AppLayout


def app_names(name: str) -> tuple[str, str]:
    route, package = names(name)
    if route == "run":
        raise ValueError(f"App name {route!r} is not available.")
    return route, package


def app_files(root: Path, name: str, layout: AppLayout) -> dict[Path, str]:
    _, package = app_names(name)
    base = layout.directory / package
    files = packages(root, base, layout.sections)
    if not layout.library:
        files[base / "providers.py"] = ""
    return files


def packages(root: Path, base: Path, paths: list[Path]) -> dict[Path, str]:
    files = {base / "__init__.py": ""}
    for path in paths:
        for directory in (*path.parents, path):
            files[base / directory / "__init__.py"] = ""
    for init in files:
        module = init.parent.with_suffix(".py")
        if (root / module).exists():
            raise ValueError(f"Package would shadow a module: {module}")
    return files
