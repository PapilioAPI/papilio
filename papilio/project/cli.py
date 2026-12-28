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
