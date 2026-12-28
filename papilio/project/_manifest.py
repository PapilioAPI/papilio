from dataclasses import dataclass
from keyword import iskeyword
from pathlib import Path
from tomllib import load
from typing import Any, TypeGuard


@dataclass(frozen=True)
class AppLayout:
    directory: Path
    library: bool
    sections: list[Path]


def read_apps(root: Path, selected: str | None, template: str | None) -> AppLayout:
    """Resolve the selected app layout at the project input boundary."""
    with (root / "pyproject.toml").open("rb") as stream:
        project = load(stream)
    return app_layout(root, project, selected, template)


def app_layout(
    root: Path, project: dict[str, Any], selected: str | None, template: str | None
) -> AppLayout:
    try:
        config = project["tool"]["papilio"]
        package = config["package"]
        options = config["apps"]
        default = options["default"]
        templates = options.get("templates", {})
        library = config["library"]
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("Invalid [tool.papilio] project configuration.") from error
    if not isinstance(package, str) or not package.isidentifier() or iskeyword(package):
        raise ValueError("Invalid [tool.papilio] package name.")
    if not isinstance(library, bool):
        raise ValueError("Invalid library flag.")
    directory = Path(package) / "apps"
    if not (root / directory / "__init__.py").is_file():
        raise ValueError(f"Missing app package: {directory}")
    if template and selected is not None:
        raise ValueError("Choose either --template or --with.")
    if not isinstance(templates, dict):
        raise ValueError("App templates must be a table.")
    if template and template not in templates:
        raise ValueError(f"Unknown app template: {template}")
    entries: object = options["templates"][template] if template else default
    if selected is not None:
        entries = [item.strip() for item in selected.split(",")]
    paths = sections(entries)
    return AppLayout(directory, library, paths)


def is_array(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def sections(entries: object) -> list[Path]:
    if not is_array(entries):
        raise ValueError("App sections must be an array.")
    result: dict[Path, None] = {}
    for value in entries:
        if not isinstance(value, str):
            raise ValueError("Expected a section name.")
        parts = value.split("/")
        if parts[0] == "providers" or any(
            not part.isidentifier() or iskeyword(part) or part.startswith("_") for part in parts
        ):
            raise ValueError(f"Invalid app section: {value!r}")
        result[Path(value)] = None
    return list(result)
