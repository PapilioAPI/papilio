from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
from string import Template


def resource(name: str) -> Traversable:
    return files("papilio").joinpath("_templates", "integrations", f"{name}.py.tmpl")


def template(name: str) -> Template:
    source = resource(name).read_text(encoding="utf-8")
    return Template(source)


def task_template(name: str) -> Template:
    source = resource(f"tasks/{name}").read_text(encoding="utf-8").rstrip()
    return Template(source)


def read_file(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def add_file(changes: dict[Path, str], path: Path, text: str, *, installed: bool) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Expected a regular integration file: {path}")
    if not path.exists():
        changes[path] = text
    elif not installed and read_file(path) != text:
        raise ValueError(f"Existing file conflicts with this integration: {path}")


def integration_templates(name: str, package: str, api: str = "fastapi") -> tuple[str, str]:
    test = f"{name}/test"
    if name == "ratelimit":
        test = f"{api}/test_ratelimit"
        source = template(f"{api}/ratelimit").substitute(
            imports="Middleware" if api == "litestar" else "",
            redis='        raise ValueError("Enable Redis before using shared quotas.")\n',
        )
    elif name == "cache":
        if api == "litestar":
            test = "litestar/test_cache"
        source = template("cache/providers").substitute(
            litestar="from litestar.types import ASGIApp, Receive, Scope, Send\n"
            if api == "litestar"
            else "",
            starlette="from starlette.types import ASGIApp, Receive, Scope, Send\n"
            if api == "fastapi"
            else "",
        )
    else:
        source = template(f"{name}/providers").substitute()
    if resource(test).is_file():
        return source, template(test).substitute(package=package)
    return source, ""
