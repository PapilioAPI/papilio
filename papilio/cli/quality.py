from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from subprocess import run
from sys import executable

from papilio.apps._files import app_names
from papilio.project._layout import Layout
from papilio.project._manifest import read_starter


class CheckTool(StrEnum):
    ALL = "all"
    RUFF = "ruff"
    PYRIGHT = "pyright"


def _named_path(parent: Path, name: str) -> Path | None:
    directory = parent / name
    module = directory.with_suffix(".py")
    if directory.is_dir():
        return directory
    if module.is_file():
        return module
    return None


def _layer_names(layers: Sequence[str]) -> tuple[str, ...]:
    for layer in layers:
        if not layer.isidentifier() or layer.startswith("_"):
            raise ValueError(f"Invalid layer name: {layer!r}.")
    unique = dict.fromkeys(layers)
    return tuple(unique)


def check_paths(root: Path, apps: Sequence[str], layers: Sequence[str]) -> list[Path]:
    if not apps and not layers:
        return []
    starter = read_starter(root)
    package = root / "src" / starter.package / "apps"
    unique = dict.fromkeys(app_names(app)[1] for app in apps)
    modules = tuple(unique)
    sections = _layer_names(layers)
    # Modular projects put apps first. Other layouts put layers first.
    if starter.layout is Layout.MODULAR:
        parents = _packages(package, modules, "app")
        targets = _matches(parents, sections, "Layer", "apps")
    else:
        parents = _packages(package, sections, "layer")
        targets = _matches(parents, modules, "App", "layers")
    unique_paths = dict.fromkeys(target.relative_to(root) for target in targets)
    return list(unique_paths)


def _packages(package: Path, names: Sequence[str], kind: str) -> list[Path]:
    if not names:
        return sorted(path for path in package.iterdir() if (path / "__init__.py").is_file())
    parents = [package / name for name in names]
    for parent in parents:
        if not (parent / "__init__.py").is_file():
            raise ValueError(f"Unknown {kind}: {parent.name}.")
    return parents


def _matches(parents: list[Path], names: Sequence[str], kind: str, scope: str) -> list[Path]:
    if not names:
        return parents
    targets: list[Path] = []
    for name in names:
        matches = [path for parent in parents if (path := _named_path(parent, name)) is not None]
        if not matches:
            raise ValueError(f"{kind} {name!r} has no files in the selected {scope}.")
        targets.extend(matches)
    return targets


def project_python(root: Path, override: Path | None = None) -> Path:
    if override is not None:
        return override.absolute()
    for path in (root / ".venv/bin/python", root / ".venv/Scripts/python.exe"):
        if path.is_file():
            return path
    return Path(executable)


def check_commands(
    root: Path,
    python: Path,
    paths: Sequence[Path],
    tool: CheckTool,
    *,
    fix: bool = False,
) -> list[list[str]]:
    if fix and tool is CheckTool.PYRIGHT:
        raise ValueError("--fix applies to Ruff.")
    scope = [str(path) for path in paths]
    commands: list[list[str]] = []
    if tool is not CheckTool.PYRIGHT:
        prefix = [str(python), "-m", "ruff"]
        options = ["--extend-exclude", ".papilio", "--force-exclude"]
        targets = scope or ["."]
        commands.append([*prefix, "check", *options, *(["--fix"] if fix else []), *targets])
        commands.append([*prefix, "format", *options, *([] if fix else ["--check"]), *targets])
    if tool is not CheckTool.RUFF:
        commands.append(
            [
                str(python),
                "-m",
                "pyright",
                "--project",
                str(root),
                "--pythonpath",
                str(python),
                *scope,
            ]
        )
    return commands


def run_checks(root: Path, commands: Sequence[Sequence[str]]) -> int:
    result = 0
    for command in commands:
        code = run(command, cwd=root, check=False).returncode
        result = max(result, code if code >= 0 else 128 - code)
    return result
