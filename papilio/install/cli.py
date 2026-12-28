from pathlib import Path
from typing import Annotated

import typer
from papilio_cli import Terminal

from .._internal._terminal import report
from .managers import Manager


def install(
    packages: Annotated[
        list[str] | None, typer.Argument(help="Optional PEP 508 requirements to add.")
    ] = None,
    path: Path = Path("."),
    manager: Annotated[
        Manager | None, typer.Option(help="Override the project manager for this run.")
    ] = None,
    group: Annotated[
        list[str] | None, typer.Option("--group", help="Include a declared dependency group.")
    ] = None,
    extra: Annotated[
        list[str] | None, typer.Option("--extra", help="Include a declared project extra.")
    ] = None,
    provider: Annotated[
        str | None, typer.Option(help="Create a named custom platform binding.")
    ] = None,
    config: Annotated[bool, typer.Option("--config", help="Include provider settings.")] = False,
    python: Annotated[
        str | None, typer.Option(help="Interpreter for a new pip environment or uv sync.")
    ] = None,
    locked: Annotated[
        bool, typer.Option("--locked", help="Require an up-to-date project lockfile.")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview without running any manager.")
    ] = False,
    json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Install the project and its dependencies using the selected manager."""
    from ._resolve import resolve
    from ._run import URL, run
    from .ui import show

    terminal = Terminal()

    def log(line: str) -> None:
        terminal.err.print(line, markup=False, highlight=False, soft_wrap=True)

    try:
        requirements = tuple(packages or ())
        groups = tuple(group or ())
        extras = tuple(extra or ())
        installation = resolve(
            path,
            requirements,
            manager=manager,
            groups=groups,
            extras=extras,
            provider=provider,
            config=config,
            python=python,
            locked=locked,
        )
        if not dry_run:
            run(installation, output=log)
        show(terminal, installation, dry_run=dry_run, json=json)
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        message = str(exc)
        safe = URL.sub("<url>", message)
        error = ValueError(safe)
        raise report(error) from exc
