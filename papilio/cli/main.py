from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Literal

import typer
from papilio_cli import Terminal
from papilio_cli.output import table
from ruamel.yaml.error import YAMLError
from tomlkit.exceptions import ParseError

from papilio.agents._install import new_agents
from papilio.catalog._registry import SHORTCUTS, capabilities
from papilio.project._create import create_project
from papilio.project._doctor import doctor
from papilio.project._layout import Layout
from papilio.project._reset import plan_reset, reset_platform

from ._add import add
from ._display import failed
from .quality import CheckTool, check_commands, check_paths, project_python, run_checks
from .tools import DevelopmentTool, run_tool

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)


@app.callback(invoke_without_command=True, no_args_is_help=True)
def root(
    show_version: Annotated[
        bool, typer.Option("--version", "-V", help="Show the installed version.", is_eager=True)
    ] = False,
) -> None:
    """Create and manage Papilio projects."""
    if show_version:
        installed_version = version("papilio-framework")
        Terminal().out.print(installed_version, highlight=False)
        raise typer.Exit()


@app.command()
def new(
    name: str,
    path: Annotated[Path | None, typer.Option(help="Destination directory.")] = None,
    api: Annotated[Literal["fastapi", "litestar"], typer.Option()] = "fastapi",
    layout: Annotated[Layout, typer.Option(help="Project architecture.")] = Layout.MODULAR,
    agents: Annotated[
        list[str] | None,
        typer.Option(
            "--agent",
            help="Include project guidance for this agent. Repeat to replace PAPILIO_AGENTS.",
        ),
    ] = None,
    no_agents: Annotated[bool, typer.Option("--no-agents", help="Ignore PAPILIO_AGENTS.")] = False,
) -> None:
    """Create a Papilio project."""
    try:
        selected = new_agents(agents, disabled=no_agents)
        project = create_project(name, path, layout, agents=selected, api=api)
    except (ValueError, OSError) as exc:
        failed(exc)
    Terminal().out.print(f"Created {project}", markup=False, highlight=False, style="green")


@app.command("list")
def list_capabilities(group: Annotated[str | None, typer.Argument()] = None) -> None:
    """List selectable capabilities and the kind of setup each provides."""
    if group == "platform":
        Terminal().out.print("papilio add platform NAME   Create config.py and providers.py.")
        return
    try:
        entries = capabilities(group)
    except ValueError as exc:
        failed(exc)
    terminal = Terminal()
    if group is None:
        groups: dict[str, int] = {}
        for entry in entries:
            groups[entry.group] = groups.get(entry.group, 0) + 1
        for name, choices in SHORTCUTS.items():
            groups[name] = len(choices)
        overview = [(name, str(size), f"papilio list {name}") for name, size in groups.items()]
        overview.append(("platform", "custom", "papilio list platform"))
        integrations = capabilities("integration")
        count = len(integrations)
        overview.insert(0, ("integration", str(count), "papilio list integration"))
        summary = table(("Group", "Options", "Explore"), overview, title="Capabilities")
        terminal.out.print(summary)
        return
    rows = ((entry.name, entry.requirement, entry.mode, entry.description) for entry in entries)
    output = table(("Option", "Dependency", "Setup", "Purpose"), rows, title=group)
    terminal.out.print(output)


app.command()(add)


@app.command(
    "tool",
    context_settings={
        "allow_extra_args": True,
        "allow_interspersed_args": False,
        "ignore_unknown_options": True,
    },
)
def tool_command(ctx: typer.Context, tool: DevelopmentTool) -> None:
    """Run an installed development tool with its native arguments."""
    try:
        root = Path.cwd()
        status = run_tool(root, tool, ctx.args)
    except (ValueError, OSError) as exc:
        failed(exc)
    if status:
        raise typer.Exit(status)


@app.command("doctor")
def check(path: Annotated[Path, typer.Option(help="Project directory.")] = Path(".")) -> None:
    """Check configuration fields required by enabled integrations."""
    terminal = Terminal()
    try:
        issues = doctor(path)
    except (ValueError, OSError, ParseError, YAMLError) as exc:
        failed(exc)
    if issues:
        for issue in issues:
            terminal.message(issue, tone="error")
        raise typer.Exit(1)
    terminal.message("Project configuration is valid.", tone="success")


@app.command("check")
def quality(
    apps: Annotated[
        list[str] | None, typer.Option("--app", help="App to check. Repeatable.")
    ] = None,
    layers: Annotated[
        list[str] | None, typer.Option("--layer", help="Layer to check. Repeatable.")
    ] = None,
    tool: Annotated[CheckTool, typer.Option(help="Quality tool to run.")] = CheckTool.ALL,
    path: Annotated[Path, typer.Option(help="Project directory.")] = Path("."),
    python: Annotated[Path | None, typer.Option(help="Project Python executable.")] = None,
    fix: Annotated[bool, typer.Option(help="Apply Ruff fixes and formatting.")] = False,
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
    except (ValueError, OSError, ParseError) as exc:
        failed(exc)
    if status:
        raise typer.Exit(status)


@app.command()
def reset(
    target: Annotated[str, typer.Argument(help="Starter component to reset.")],
    path: Annotated[Path, typer.Option(help="Project directory.")] = Path("."),
    files: Annotated[
        list[Path] | None, typer.Option("--file", help="Platform file to reset. Repeatable.")
    ] = None,
    apply: Annotated[bool, typer.Option(help="Back up and restore the selected files.")] = False,
) -> None:
    """Preview or restore managed platform files from the starter."""
    if target != "platform":
        error = ValueError("Usage: papilio reset platform")
        failed(error)
    root = path.absolute()
    try:
        changes = plan_reset(root, files or [])
        backup = reset_platform(root, changes) if apply and changes else None
    except (ValueError, OSError, ParseError) as exc:
        failed(exc)
    terminal = Terminal()
    if not changes:
        terminal.message("Selected platform files match the starter.")
        return
    action = "Restored" if apply else "Preview"
    rows = [(action, file.relative_to(root).as_posix()) for file in changes]
    output = table(("Action", "File"), rows, title="Platform files")
    terminal.out.print(output)
    if backup is not None:
        terminal.message(f"Backup: {backup.relative_to(root)}", tone="success")
