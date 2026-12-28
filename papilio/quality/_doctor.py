"""Inspect a project offline without importing its applications or providers."""

import ast
from pathlib import Path
from tomllib import loads

from .._internal._files import Files, check_path
from ..install.managers import Manager
from ..integrations._project import MANIFEST, project_options
from ..project._history import HISTORY, history, managed
from ..project._manifest import app_layout
from ..project._runtime import runtime
from ._settings import settings


def definitions(tree: ast.Module) -> set[str]:
    return {
        item.name
        for item in tree.body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and not item.name.startswith("_")
    }


def inspect_file(path: Path, file: Path, expected: str) -> list[str]:
    if not file.is_file():
        return [f"Missing file: {path}"]
    if path.suffix != ".py":
        return []
    actual = file.read_bytes()
    if actual == expected.encode():
        return []
    try:
        tree = ast.parse(actual)
    except (SyntaxError, ValueError) as exc:
        line = exc.lineno if isinstance(exc, SyntaxError) else "?"
        return [f"Invalid Python in {path} (line {line})."]
    if path.parent.name != "boot":
        return []
    template = ast.parse(expected)
    missing = definitions(template) - definitions(tree)
    return [f"Missing {name} in {path}." for name in sorted(missing)]


def runtime_files(root: Path, package: Path, files: Files) -> list[str]:
    issues: list[str] = []
    checked: set[Path] = set()
    for path, content in files.items():
        if not path.is_relative_to(package):
            continue
        check_path(root, path, checked)
        findings = inspect_file(path, root / path, content)
        issues.extend(findings)
    return issues


def baseline(root: Path, expected: Files) -> list[str]:
    record = root / HISTORY
    if record.is_symlink() or record.parent.is_symlink():
        return ["Refusing linked template history."]
    if not record.is_file():
        return [f"Missing {HISTORY}. Review papilio update --templates --adopt."]
    text = record.read_bytes().decode()
    previous = history(text)
    paths = {path.as_posix() for path in expected}
    return [f"Template history mismatch: {path}" for path in sorted(paths ^ previous.keys())]


def doctor(root: Path) -> list[str]:
    checked: set[Path] = set()
    check_path(root, MANIFEST, checked)
    text = (root / MANIFEST).read_text(encoding="utf-8")
    document = loads(text)
    options, choices = project_options(document)
    layout = app_layout(root, document, None, None)
    package = layout.directory.parent
    if layout.library:
        Manager(options["manager"])
        if choices:
            return ["A library cannot declare runtime integrations."]
        return runtime_files(
            root, package, {package / "__init__.py": "", layout.directory / "__init__.py": ""}
        )
    output = runtime(options, choices)
    issues = runtime_files(root, package, output.files)
    expected = managed(output.files, options)
    records = baseline(root, expected)
    issues.extend(records)
    configuration = settings(root, choices, output.defaults)
    issues.extend(configuration)
    if "redis" in output.defaults and "redis" not in options["integrations"]:
        issues.append("Missing Redis selection. Run papilio add redis.")
    return issues
