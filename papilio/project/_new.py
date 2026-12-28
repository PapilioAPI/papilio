from pathlib import Path
from sys import stdlib_module_names

from .._internal._files import Files
from .._internal._names import names
from ..install.managers import Manager


def project_names(name: str) -> tuple[str, str]:
    distribution, package = names(name)
    if package in stdlib_module_names or package in {
        "papilio",
        "papilio_helpers",
        "papilio_cli",
        "dishka",
        "typer",
        "tests",
    }:
        raise ValueError(f"Reserved package name: {package}")
    return distribution, package


def project_files(name: str, manager: Manager, *, library: bool) -> Files:
    """Render the common project and only the selected runtime."""
    from jinja2 import Environment, PackageLoader, StrictUndefined

    distribution, package = project_names(name)
    loader = PackageLoader("papilio.project")
    templates = Environment(
        loader=loader,
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    files: Files = {}
    for source in templates.list_templates(extensions=("jinja",)):
        path = Path(source).with_suffix("")
        if path.name == "gitignore":
            path = Path(".gitignore")
        if path.parts[0] == "boot" or path.name == "app.py":
            if library:
                continue
            path = Path(package) / path
        template = templates.get_template(source)
        files[path] = template.render(
            distribution=distribution,
            package=package,
            manager=manager,
            library=library,
            slots={},
            groups={},
            configs=[],
            bindings=[],
            sections={},
            processes="",
            discovery={},
        )

    base = Path(package)
    files[base / "__init__.py"] = ""
    files[base / "apps/__init__.py"] = ""
    files[Path("tests/unit/__init__.py")] = ""
    files[Path("tests/integration/__init__.py")] = ""
    if not library:
        files[base / "platform/__init__.py"] = ""
        files[base / "boot/__init__.py"] = ""
        files[Path("config.yml")] = "{}\n"
        files[Path("config.example.yml")] = "{}\n"
        files[Path("tests/runtime/__init__.py")] = ""
    return files
