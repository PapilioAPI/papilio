from pathlib import Path
from subprocess import CalledProcessError
from typing import Annotated

import typer
from papilio_cli import Terminal

from .._internal._terminal import report
from ._groups import DevelopmentTool


def add_tool(
    tools: Annotated[list[DevelopmentTool], typer.Argument()],
    path: Path = Path("."),
    dry_run: Annotated[bool, typer.Option("--dry-run")] = False,
    json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Install isolated project tools, keeping runtime dependencies unchanged."""
    from ..install._run import URL
    from ._groups import groups
    from ._install import install_tools, save

    root = path.absolute()
    manifest = root / "pyproject.toml"
    unique = dict.fromkeys(tools)
    selected = list(unique)
    terminal = Terminal()

    def advance(message: str) -> None:
        if not json and message:
            typer.echo(message, err=True)

    try:
        if root.is_symlink() or manifest.is_symlink():
            raise ValueError("Refusing a linked project or manifest.")
        original = manifest.read_bytes().decode()
        candidate = groups(original, selected)
        if dry_run:
            if not json:
                lines = (f"Will install {name} in .papilio/tools/" for name in selected)
                preview = "\n".join(lines)
                typer.echo(preview)
        else:
            advance("Preparing tools: " + ", ".join(selected))
            notice = install_tools(root, selected, candidate, advance)
            clean = URL.sub("<url>", notice)
            advance(clean)
            advance("Saving tool settings")
            save(manifest, original, candidate)
            advance("Development tools are ready")
        if json:
            terminal.json({"tools": selected, "dry_run": dry_run})
    except CalledProcessError as exc:
        detail = URL.sub("<url>", exc.stderr or exc.stdout or "")
        typer.echo(f"{detail}\nTool installation failed with exit code {exc.returncode}.", err=True)
        raise typer.Exit(1) from exc
    except (ValueError, OSError) as exc:
        raise report(exc) from exc


def tool(ctx: typer.Context, name: Annotated[DevelopmentTool, typer.Argument()]) -> None:
    """Forward native arguments to the selected tool in the current project."""
    from ._environment import run_tool

    try:
        root = Path.cwd()
        code = run_tool(root, name, ctx.args)
    except (ValueError, OSError) as exc:
        raise report(exc) from exc
    raise typer.Exit(code)
