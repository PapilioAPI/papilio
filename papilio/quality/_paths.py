"""Resolve a check scope before launching any tool, especially Ruff with --fix."""

from collections.abc import Sequence
from pathlib import Path

from .._internal._files import check_path
from ..apps._app import app_names
from ..project._manifest import read_apps, sections


def check_paths(root: Path, apps: Sequence[str], layers: Sequence[str]) -> list[Path]:
    if not apps and not layers:
        return []
    base = read_apps(root, None, None).directory
    names = dict.fromkeys(app_names(app)[1] for app in apps)
    parents = [base / name for name in names]
    if not parents:
        parents = sorted(
            base / path.name for path in (root / base).iterdir() if (path / "__init__.py").is_file()
        )
    checked: set[Path] = set()
    for parent in parents:
        init = parent / "__init__.py"
        check_path(root, init, checked)
        if not (root / init).is_file():
            raise ValueError(f"Unknown app: {parent.name}.")
    if not layers:
        return parents

    selected: list[Path] = []
    for layer in dict.fromkeys(layers):
        if layer != "providers":
            sections([layer])
        matches = layer_paths(root, parents, layer, checked)
        if not matches:
            raise ValueError(f"Layer {layer!r} has no files in the selected apps.")
        selected.extend(matches)
    return selected


def layer_paths(root: Path, apps: list[Path], layer: str, checked: set[Path]) -> list[Path]:
    matches: list[Path] = []
    for app in apps:
        path = app / layer
        check_path(root, path, checked)
        if (root / path).is_dir():
            matches.append(path)
            continue
        module = path.with_suffix(".py")
        check_path(root, module, checked)
        if (root / module).is_file():
            matches.append(module)
    return matches
