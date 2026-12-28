from pathlib import Path

from .._internal._files import Files
from .._internal._names import names
from ..project._manifest import AppLayout
from ._app import app_names, packages


def feature_files(root: Path, owner: str, name: str, layout: AppLayout) -> Files:
    """Extend an existing app without taking ownership of its existing modules."""
    _, package = app_names(owner)
    app = layout.directory / package
    paths = layout.sections
    if not (root / app / "__init__.py").is_file():
        raise ValueError(f"Unknown app: {app.name}")
    if not paths:
        raise ValueError("Select at least one section with --with.")
    _, module = names(name)
    initializers = packages(root, app, paths)
    files = {path: "" for path in initializers if not (root / path).is_file()}
    for path in paths:
        target = app / path / module
        if (root / target).exists() or target / "__init__.py" in initializers:
            raise ValueError(f"Feature would shadow a package: {path / module}")
        files[app / path / f"{module}.py"] = ""
    return files
