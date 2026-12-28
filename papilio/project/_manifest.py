from collections.abc import Mapping, MutableSequence, Sequence
from dataclasses import dataclass
from pathlib import Path
from tomllib import load
from typing import TypeGuard, cast

import tomlkit
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from tomlkit.items import Array, Table

from papilio.catalog._types import Capability
from papilio.integrations._selection import read_selection
from papilio.project._layout import Layout


def _is_table(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _dependencies(project: Table) -> MutableSequence[str]:
    if "dependencies" not in project:
        project["dependencies"] = tomlkit.array()
    dependencies = project["dependencies"]
    if not isinstance(dependencies, Array):
        raise ValueError("project.dependencies must be a TOML array.")
    return cast(MutableSequence[str], dependencies)


def _add_requirement(
    dependencies: MutableSequence[str], target: Requirement, *, require_version: bool = False
) -> None:
    distribution = canonicalize_name(target.name)
    for index, value in enumerate(dependencies):
        current = Requirement(value)
        if canonicalize_name(current.name) == distribution and current.marker is None:
            if require_version:
                if current.url is not None or any(
                    pin.operator in {"==", "==="}
                    and not pin.version.endswith(".*")
                    and not target.specifier.contains(pin.version, prereleases=True)
                    for pin in current.specifier
                ):
                    raise ValueError(f"{target.name} requires {target.specifier}; found {current}.")
                current.specifier &= target.specifier
            elif current.extras.issuperset(target.extras):
                return
            current.extras.update(target.extras)
            if Requirement(value) != current:
                dependencies[index] = str(current)
            return
    text = str(target)
    dependencies.append(text)


def project_settings(document: Mapping[str, object]) -> tuple[str, Mapping[str, object]]:
    tool = document.get("tool")
    config = tool.get("papilio") if _is_table(tool) else None
    if not _is_table(config):
        raise ValueError("Expected the generated [tool.papilio] table in pyproject.toml.")
    package = config.get("package")
    if not isinstance(package, str) or not package.isidentifier():
        raise ValueError("Expected the generated [tool.papilio] package setting in pyproject.toml.")
    return package, config


@dataclass(frozen=True, slots=True)
class Starter:
    name: str
    package: str
    layout: Layout
    api: str
    integrations: tuple[str, ...] = ()


def read_manifest(root: Path) -> Mapping[str, object]:
    """Only edits need tomlkit to preserve comments and formatting."""
    with (root / "pyproject.toml").open("rb") as stream:
        return load(stream)


def read_starter(root: Path) -> Starter:
    document = read_manifest(root)
    package, settings = project_settings(document)
    value = settings.get("layout")
    if not isinstance(value, str) or value not in tuple(Layout):
        raise ValueError("tool.papilio.layout must be modular, layered or mvc.")
    project = document.get("project")
    name = project.get("name") if _is_table(project) else None
    if not isinstance(name, str) or not name:
        raise ValueError("Expected project.name in pyproject.toml.")
    layout = Layout(value)
    api = settings.get("api", "fastapi")
    if not isinstance(api, str) or api not in ("fastapi", "litestar"):
        raise ValueError(f"Unknown API backend: {api}")
    selected = read_selection(settings) if "integrations" in settings else []
    integrations = tuple(selected)
    return Starter(name, package, layout, api, integrations)


def add_dependencies(document: tomlkit.TOMLDocument, entries: Sequence[Capability]) -> None:
    project = document["project"] if "project" in document else None
    if not isinstance(project, Table):
        raise ValueError("Expected a [project] table in pyproject.toml.")

    dependencies = _dependencies(project)
    api = (
        project_settings(document)[1].get("api")
        if "tool" in document and any(entry.integration for entry in entries)
        else None
    )
    for entry in entries:
        if entry.group == "platform":
            continue
        requirement = entry.requirement
        if api == "litestar" and entry.integration in ("auth", "ratelimit"):
            requirement = requirement.replace("fastapi-", "litestar-").replace("0.5.1", "0.5.0")
        target = Requirement(requirement)
        _add_requirement(dependencies, target, require_version=entry.mode == "recipe")
        if entry.integration.startswith("celery-"):
            anyio = Requirement("anyio>=4.0,<5")
            _add_requirement(dependencies, anyio, require_version=True)
        if entry.integration == "db":
            if entry.name == "postgres":
                postgres = Requirement("asyncpg>=0.30,<1")
                _add_requirement(dependencies, postgres)
            sqlite = Requirement("aiosqlite>=0.20,<1")
            _add_requirement(dependencies, sqlite)
