from collections.abc import Sequence
from importlib.resources import files
from importlib.resources.abc import Traversable
from keyword import iskeyword
from pathlib import Path
from re import fullmatch
from string import Template
from sys import stdlib_module_names

from papilio.agents._install import agent_files
from papilio.apps._files import write_new_files
from papilio.integrations._bootstrap import integration_sources
from papilio.integrations._install import template
from papilio.project._layout import Layout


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
    sources = files("papilio").joinpath("_templates")
    values = {
        "project": slug,
        "api": api,
        "openapi": "/schema/openapi.json" if api == "litestar" else "/openapi.json",
        "package": package,
        "layout": layout.value,
        "api_section": layout.api_section,
        "cli_owner": layout.cli_owner,
        "section_depth": "1" if layout is Layout.MODULAR else "0",
    }
    for parts in integration_sources([], api).values():
        values.update(parts)
    template_dir = sources.joinpath("modular")
    changes = _render(template_dir, target, values)
    if api == "litestar":
        changes[target / "src" / package / "bootstrap/api.py"] = template(
            "litestar/api"
        ).substitute(values)
        changes[target / "tests/integration/test_web.py"] = template(
            "litestar/test_web"
        ).substitute(values)
    changes[target / "config.yml"] = changes[target / "config.example.yml"]
    changes.update(instructions)
    write_new_files(changes, new_root=target)
    return target


def _render(source: Traversable, target: Path, values: dict[str, str]) -> dict[Path, str]:
    output: dict[Path, str] = {}
    for resource in source.iterdir():
        name = resource.name.removesuffix(".tmpl")
        if resource.is_dir():
            destination = target / name if name != "project" else target / "src" / values["package"]
            children = _render(resource, destination, values)
            output.update(children)
            continue
        destination = target / (f".{name}" if name in {"gitignore", "dockerignore"} else name)
        source_text = resource.read_text(encoding="utf-8")
        template = Template(source_text)
        rendered = template.substitute(values)
        output[destination] = rendered
    return output
