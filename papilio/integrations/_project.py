"""Compare the previous selection with the requested one before writing."""

from collections.abc import Callable
from io import StringIO
from keyword import iskeyword
from pathlib import Path
from typing import Any

import tomlkit
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from .._internal._files import Files
from .._internal._names import names
from ..project._history import HISTORY, snapshot
from ._render import render
from ._requirements import merge, python_target, requirements
from ._select import Choice, combine, select

MANIFEST = Path("pyproject.toml")


def settings(text: str, defaults: dict[str, str]) -> str:
    """Merge missing fields without copying local configuration into the example."""
    yaml: Any = YAML()
    yaml.preserve_quotes = True
    try:
        raw: Any = yaml.load(text)
        data: dict[str, Any] = raw or {}
        if raw is not None and not isinstance(raw, dict):
            raise ValueError("Expected a mapping in the project YAML.")
        for key, content in defaults.items():
            value = yaml.load(content)
            if key not in data:
                data[key] = value
            elif not isinstance(data[key], dict):
                raise ValueError(f"Expected a mapping for {key} in the project YAML.")
            else:
                for field, initial in value.items():
                    data[key].setdefault(field, initial)
        output = StringIO()
        yaml.dump(data, output)
        return output.getvalue()
    except YAMLError as exc:
        raise ValueError("Invalid project YAML.") from exc


def project_options(doc: Any) -> tuple[Any, list[Choice]]:
    """Read the generator-owned part of pyproject.toml at the CLI boundary."""
    try:
        options = doc["tool"]["papilio"]
        package = options["package"]
        if names(package)[1] != package or not isinstance(options["library"], bool):
            raise ValueError("Invalid package name or library flag.")
        for section in options.get("discovery", {}).values():
            if not isinstance(section, str) or not all(
                part.isidentifier() and not iskeyword(part) for part in section.split(".")
            ):
                raise ValueError(f"Invalid discovery section: {section!r}")
        current: list[Choice] = []
        for slot, entry in options.get("integrations", {}).items():
            choice = select(**entry)
            if choice.slot != slot:
                raise ValueError(f"Invalid integration slot: {slot}")
            current.append(choice)
        return options, current
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("Invalid [tool.papilio] configuration.") from exc


def record(options: Any, before: dict[str, Choice], after: dict[str, Choice]) -> None:
    if "integrations" not in options:
        options["integrations"] = tomlkit.table()
    table = options["integrations"]
    for slot, selected in after.items():
        if selected == before.get(slot):
            continue
        entry = tomlkit.inline_table()
        entry["key"] = selected.recipe.key
        if selected.name:
            entry["name"] = selected.name
        if selected.results:
            entry["results"] = selected.results
        table[slot] = entry


def plan(
    root: Path,
    additions: list[Choice],
    dependencies: list[str],
    *,
    starter: Files | None = None,
) -> tuple[Files, Files]:
    def read(path: Path) -> str:
        if starter is not None:
            return starter[path]
        target = root / path
        if target.is_symlink():
            raise ValueError(f"Refusing a symbolic link: {target}")
        return target.read_bytes().decode()

    text = read(MANIFEST)
    doc: Any = tomlkit.parse(text)
    options, current = project_options(doc)
    before = combine(current, [])
    after = combine(current, additions)
    files: Files = {}
    originals: Files = {}
    if before != after:
        if options["library"]:
            raise ValueError("Use add package to add dependencies to a library.")
        files, originals, processes = runtime_changes(options, before, after, read)
        record(options, before, after)
        if starter is None and (root / HISTORY).exists():
            if (root / HISTORY.parent).is_symlink():
                raise ValueError("Refusing a linked template directory.")
            previous = read(HISTORY)
            originals[HISTORY] = previous
            files[HISTORY] = snapshot(files, options, previous)
        if processes:
            dependencies = [*dependencies, "honcho>=2,<3"]
    choices = after.values()
    requested = [*requirements(choices), *dependencies]
    dependencies_for(doc["project"], requested)
    updated = tomlkit.dumps(doc)
    if updated != text:
        originals[MANIFEST] = text
        files[MANIFEST] = updated
    return files, originals


def runtime_changes(
    options: Any, before: dict[str, Choice], after: dict[str, Choice], read: Callable[[Path], str]
) -> tuple[Files, Files, bool]:
    package = options["package"]
    files: Files = {}
    originals: Files = {}
    discovery = options.get("discovery", {})
    old = render(package, before, discovery)
    new = render(package, after, discovery)
    for path, content in new.files.items():
        if old.files.get(path) == content:
            continue
        files[path] = content
        if path in old.files:
            originals[path] = old.files[path]
    defaults = {k: v for k, v in new.defaults.items() if old.defaults.get(k) != v}
    if defaults:
        for path in (Path("config.yml"), Path("config.example.yml")):
            original = read(path)
            updated = settings(original, defaults)
            if original != updated:
                originals[path] = original
                files[path] = updated
    return files, originals, Path(package, "boot/Procfile") in new.files


def dependencies_for(project: Any, requested: list[str]) -> None:
    declared = project["dependencies"]
    existing = list(declared)
    merged = merge(existing, requested)
    for index, value in enumerate(merged):
        if index == len(declared):
            declared.append(value)
        elif declared[index] != value:
            declared[index] = value
    project["requires-python"] = python_target(project["requires-python"], requested)
