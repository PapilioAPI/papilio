from pathlib import Path
from typing import Annotated

import typer
from papilio_cli import Terminal

from .._internal._terminal import report
from ._checks import CheckTool, check_commands, project_python, run_checks
from ._paths import check_paths


def check(
    apps: Annotated[
        list[str] | None, typer.Option("--app", help="App to check. Repeatable.")
    ] = None,
    layers: Annotated[
        list[str] | None, typer.Option("--layer", help="App section, e.g. api/schemas. Repeatable.")
    ] = None,
    tool: CheckTool = CheckTool.ALL,
    path: Path = Path("."),
    python: Annotated[Path | None, typer.Option(help="Project Python executable.")] = None,
    fix: Annotated[bool, typer.Option("--fix", help="Apply Ruff fixes and formatting.")] = False,
) -> None:
    """Run Ruff and Pyright for a project, apps, or layers."""
    root = path.absolute()
    try:
        scope = check_paths(root, apps or [], layers or [])
        interpreter = project_python(root, python)
        commands = check_commands(root, interpreter, scope, tool, fix=fix)
        label = ", ".join(str(target) for target in scope) or "whole project"
        Terminal().message(f"Checking {label}")
        status = run_checks(root, commands)
    except (ValueError, OSError) as exc:
        raise report(exc) from exc
    if status:
        raise typer.Exit(status)


def doctor(
    path: Path = Path("."),
    json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Inspect project files and settings without starting the application."""
    from ._doctor import doctor as inspect_project

    root = path.absolute()
    terminal = Terminal()
    try:
        issues = inspect_project(root)
    except (ValueError, KeyError, OSError) as exc:
        issues = [str(exc)]
    if json:
        terminal.json({"ok": not issues, "issues": issues})
    elif issues:
        for issue in issues:
            terminal.message(issue, tone="error")
    else:
        terminal.message("Project configuration is valid.", tone="success")
    if issues:
        raise typer.Exit(1)
