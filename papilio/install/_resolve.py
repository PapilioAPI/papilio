"""Plan an install from local project metadata without executing project code."""

from dataclasses import dataclass
from pathlib import Path
from tomllib import loads

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from .._internal._files import Files, new_files
from ..integrations._catalog import package_requirement, packages
from ..integrations._project import MANIFEST, plan
from ..integrations._select import select
from .managers import Command, Manager, commands, project_lock


@dataclass(frozen=True)
class Installation:
    root: Path
    manager: Manager
    commands: list[Command]
    dependencies: list[str]
    files: Files
    originals: Files
    manifest: str
    lock: Path | None
    locked: bool


def dependency(value: str) -> str:
    try:
        req = Requirement(value)
    except InvalidRequirement as exc:
        raise ValueError(
            "Expected a PEP 508 requirement, including a name for direct URLs."
        ) from exc
    name = canonicalize_name(req.name)
    if name not in packages():
        return value
    extras = list(req.extras)
    default = package_requirement(name, extras)
    if req.specifier or req.url:
        return value
    if req.marker:
        return f"{default}; {req.marker}"
    return default


def resolve(
    root: Path,
    requirements: tuple[str, ...] = (),
    *,
    manager: Manager | None = None,
    groups: tuple[str, ...] = (),
    extras: tuple[str, ...] = (),
    provider: str | None = None,
    config: bool = False,
    locked: bool = False,
    python: str | None = None,
) -> Installation:
    root = root.absolute()
    path = root / MANIFEST
    if root.is_symlink() or path.is_symlink():
        raise ValueError("Refusing a linked pyproject.toml.")
    manifest = path.read_bytes().decode()
    project = loads(manifest)
    try:
        default = Manager(project["tool"]["papilio"]["manager"])
        selected = manager or default
        metadata = project["project"]
    except (TypeError, KeyError, ValueError) as exc:
        raise ValueError("Expected a Papilio project with a valid manager.") from exc
    lock = project_lock(root, selected, locked)
    for group in groups:
        if group not in project.get("dependency-groups", {}) and not (
            selected == Manager.poetry
            and group in project["tool"].get("poetry", {}).get("group", {})
        ):
            raise ValueError(f"Unknown dependency group: {group}")
    for extra in extras:
        if extra not in metadata.get("optional-dependencies", {}):
            raise ValueError(f"Unknown project extra: {extra}")
    if config and not provider:
        raise ValueError("--config requires --provider NAME.")
    group_table = project.get("dependency-groups")
    steps = commands(
        root,
        selected,
        locked=locked,
        groups=groups,
        extras=extras,
        python=python,
        group_table=group_table,
    )
    files: Files = {}
    originals: Files = {}
    deps = [dependency(value) for value in requirements]
    if deps or provider:
        choices = (
            [select("platform:config" if config else "platform:provider", provider)]
            if provider
            else []
        )
        changes, originals = plan(root, choices, deps)
        files = new_files(root, changes, originals)
        if locked and MANIFEST in files and deps:
            raise ValueError("Cannot change requirements with --locked.")
    return Installation(root, selected, steps, deps, files, originals, manifest, lock, locked)
