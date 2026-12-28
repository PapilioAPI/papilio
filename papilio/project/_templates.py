"""Render the same starter sources for project creation and platform reset."""

from collections.abc import Sequence
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
from string import Template

from papilio.integrations._bootstrap import integration_sources
from papilio.integrations._templates import template

from ._layout import Layout
from ._manifest import Starter


def _values(starter: Starter) -> dict[str, str]:
    layout = starter.layout
    api = starter.api
    values = {
        "project": starter.name,
        "api": api,
        "openapi": "/schema/openapi.json" if api == "litestar" else "/openapi.json",
        "package": starter.package,
        "layout": layout.value,
        "api_section": layout.api_section,
        "cli_owner": layout.cli_owner,
        "section_depth": "1" if layout is Layout.MODULAR else "0",
    }
    for parts in integration_sources(starter.integrations, api).values():
        values.update(parts)
    return values


def project_files(target: Path, starter: Starter) -> dict[Path, str]:
    values = _values(starter)
    source = files("papilio").joinpath("_templates", "modular")
    changes = _render(source, target, values)
    if starter.api == "litestar":
        changes[target / "tests/integration/test_web.py"] = template(
            "litestar/test_web"
        ).substitute(values)
    return changes


def platform_files(starter: Starter, selected: Sequence[Path]) -> dict[Path, str]:
    # Only framework-owned directories can be restored. Application code is excluded.
    values = _values(starter)
    source = files("papilio").joinpath("_templates", "modular", "project")
    folders = ("platform", "bootstrap", "cli")
    changes: dict[Path, str] = {}
    if selected:
        for path in selected:
            if not path.parts or path.parts[0] not in folders or ".." in path.parts:
                continue
            item = source.joinpath(*path.parts[:-1], path.name + ".tmpl")
            if item.is_file():
                changes[path] = _render_file(item, path, values)
        return changes

    for folder in folders:
        directory = source.joinpath(folder)
        prefix = Path(folder)
        changes |= _render(directory, prefix, values)
    return changes


def _render(source: Traversable, target: Path, values: dict[str, str]) -> dict[Path, str]:
    output: dict[Path, str] = {}
    entries = source.iterdir()
    for resource in sorted(entries, key=lambda item: item.name):
        name = resource.name.removesuffix(".tmpl")
        if resource.is_dir():
            destination = target / name if name != "project" else target / "src" / values["package"]
            children = _render(resource, destination, values)
            output.update(children)
            continue
        destination = target / (f".{name}" if name in {"gitignore", "dockerignore"} else name)
        output[destination] = _render_file(resource, destination, values)
    return output


def _render_file(resource: Traversable, path: Path, values: dict[str, str]) -> str:
    if path.parts[-2:] == ("bootstrap", "api.py") and values["api"] == "litestar":
        return template("litestar/api").substitute(values)
    text = resource.read_text(encoding="utf-8")
    return Template(text).substitute(values)
