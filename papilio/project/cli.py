import tomllib
from pathlib import Path
from typing import Annotated

import typer

from .._internal._files import apply
from .._internal._terminal import report, show
from ..install.managers import Manager
from ._history import HISTORY, snapshot
from ._new import project_files


def new(
    name: str,
    path: Annotated[Path | None, typer.Option(help="Destination directory.")] = None,
    manager: Manager = Manager.pip,
    api: str | None = None,
    db: str | None = None,
    agent: Annotated[
        list[str] | None, typer.Option("--agent", help="Repeat for multiple clients.")
    ] = None,
    no_agents: Annotated[bool, typer.Option("--no-agents")] = False,
    minimal: Annotated[bool, typer.Option("--minimal", help="CLI only, no integrations.")] = False,
    library: Annotated[bool, typer.Option("--library", help="No runtime or CLI.")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run")] = False,
    json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Create an apps-based Python project."""
    if library and minimal:
        raise typer.BadParameter("Choose either --minimal or --library.")
    if (minimal or library) and (api or db):
        raise typer.BadParameter("Select integrations only for a runtime project.")
    try:
        files = project_files(name, manager, library=library)
        root = (path or Path(name)).absolute()
        if api or db:
            from ..integrations._project import plan
            from ..integrations._select import Choice, select

            choices: list[Choice] = []
            if api:
                selected = select(f"api:{api}")
                choices.append(selected)
            if db:
                selected = select(f"db:{db}")
                choices.append(selected)
            edits, _ = plan(root, choices, [], starter=files)
            files.update(edits)
        if not library:
            options = tomllib.loads(files[Path("pyproject.toml")])["tool"]["papilio"]
            files[HISTORY] = snapshot(files, options)
        from ..agents._profiles import guidance, selection

        agents = selection(agent, no_agents)
        if agents:
            override = root / "AGENTS.override.md"
            if "codex" in agents and (override.exists() or override.is_symlink()):
                raise ValueError("Resolve AGENTS.override.md before installing Codex guidance.")
            instructions = guidance(agents)
            files.update(instructions)
        planned = apply(root, files, dry_run=dry_run)
        show(root, planned, dry_run=dry_run, json=json)
    except (ValueError, OSError) as exc:
        raise report(exc) from exc


def reset(
    target: Annotated[str, typer.Argument(help="Component to restore (platform).")],
    path: Path = Path("."),
    files: Annotated[
        list[Path] | None, typer.Option("--file", help="Package-relative path. Repeatable.")
    ] = None,
    apply: Annotated[
        bool, typer.Option("--apply", help="Back up and restore selected files.")
    ] = False,
    json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Preview or restore managed files from the recorded project baseline."""
    from papilio_cli import Terminal

    from ._reset import plan_reset, reset_platform

    root = path.absolute()
    terminal = Terminal()
    try:
        if target != "platform":
            raise ValueError("Usage: papilio reset platform")
        if files and any(p.is_absolute() or ".." in p.parts for p in files):
            raise ValueError("Use package-relative paths, e.g. boot/config.py.")
        changes = plan_reset(root, files or [])
        backup = reset_platform(root, changes) if apply else None
    except (ValueError, KeyError, OSError) as exc:
        raise report(exc) from exc
    paths = [p.as_posix() for p in changes.files]
    if json:
        terminal.json(
            {
                "files": paths,
                "dry_run": not apply,
                "backup": backup.relative_to(root).as_posix() if backup else None,
            }
        )
        return
    if not paths:
        terminal.message("Selected files match the project baseline.")
        return
    action = "Restored" if apply else "Preview"
    for name in paths:
        terminal.out.print(f"{action}  {name}", markup=False)
    if backup:
        terminal.message(f"Backup: {backup.relative_to(root)}", tone="success")
