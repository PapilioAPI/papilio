from pathlib import Path
from subprocess import CalledProcessError
from typing import Annotated

import typer
from papilio_cli import Terminal
from papilio_cli.output import table
from ruamel.yaml.error import YAMLError
from tomlkit.exceptions import ParseError

from papilio._internal._changes import apply_changes
from papilio.agents._install import agent_actions, agent_files
from papilio.apps._create import plan_app
from papilio.apps._files import write_new_files
from papilio.catalog._select import select
from papilio.project._add import plan_add
from papilio.project._manifest import read_starter

from ._display import failed, installation
from .tools import DevelopmentTool, install_tools, plan_tool_groups, save_tool_groups


def add(
    group: Annotated[str, typer.Argument(help="App, agents, tool, or a group from papilio list.")],
    options: Annotated[list[str] | None, typer.Argument()] = None,
    broker: Annotated[str | None, typer.Option(help="Task broker.")] = None,
    results: Annotated[
        str | None, typer.Option(help="Store Taskiq or FastStream results in Redis.")
    ] = None,
    name: Annotated[
        str | None, typer.Option("--name", help="Separate Taskiq or FastStream instance.")
    ] = None,
    path: Annotated[Path, typer.Option(help="Project directory.")] = Path("."),
    dry_run: Annotated[bool, typer.Option(help="Preview without editing files.")] = False,
) -> None:
    """Add an app, agent instructions, dependency, integration or development tool.

    Create an empty app with papilio add app shop.
    See papilio list integration. Combine clients with papilio add integration
    aiohttp grpc. Choose a worker with papilio add tasks taskiq --broker redis.
    """
    root = path.absolute()
    if results is not None and group in {"agents", "tool", "app"}:
        error = ValueError("Use --results redis with Taskiq or FastStream.")
        failed(error)
    if group == "agents":
        if broker is not None or name is not None or not options:
            error = ValueError("Usage: papilio add agents AGENT [AGENT ...]")
            failed(error)
        _add_agents(root, options, dry_run=dry_run)
        return
    if group == "tool":
        if broker is not None or name is not None or not options:
            error = ValueError("Usage: papilio add tool graphify|ast-grep")
            failed(error)
        try:
            unique = dict.fromkeys(DevelopmentTool(option) for option in options)
            tools = list(unique)
        except ValueError as exc:
            failed(exc)
        _add_tools(root, tools, dry_run=dry_run)
        return
    if group == "app":
        if broker is not None or name is not None or not options or len(options) != 1:
            usage_error = ValueError("Usage: papilio add app NAME")
            failed(usage_error)
        _add_app(root, options[0], dry_run=dry_run)
        return
    _add_capabilities(root, group, options or [], broker, name, results, dry_run=dry_run)


def _add_capabilities(
    root: Path,
    group: str,
    options: list[str],
    broker: str | None,
    name: str | None,
    results: str | None,
    *,
    dry_run: bool,
) -> None:
    terminal = Terminal()
    try:
        choices = select(group, options, broker, instance=name, results=results)
        changes = plan_add(root, choices)
        if not dry_run and changes:
            with installation(terminal, "Applying project capabilities", 1) as advance:
                apply_changes(root, changes)
                advance("Project capabilities updated")
    except (ValueError, OSError, ParseError, YAMLError) as exc:
        failed(exc)
    if changes:
        rows = [
            ("Preview" if dry_run else "Updated", file.relative_to(root).as_posix())
            for file in changes
        ]
        title = "Capability preview" if dry_run else "Project capabilities"
        output = table(("Action", "File"), rows, title=title)
        terminal.out.print(output)
    else:
        terminal.message("Project is already up to date.")
    if any(entry.mode == "dependency" for entry in choices):
        terminal.message("Dependency selections are recorded in pyproject.toml.")
    if changes and not dry_run:
        terminal.message("Install updated dependencies with: python -m pip install -e .")


def _add_agents(root: Path, agents: list[str], *, dry_run: bool) -> None:
    try:
        starter = read_starter(root)
        files = agent_files(root, starter.layout, agents)
        actions = agent_actions(root, files, agents)
        conflicts = [path for path, action in actions.items() if action == "Conflict"]
        if not dry_run and not conflicts:
            changes = {path: files[path] for path, action in actions.items() if action == "Create"}
            write_new_files(changes)
    except (ValueError, OSError, ParseError) as exc:
        failed(exc)

    terminal = Terminal()
    for path, action in actions.items():
        relative = path.relative_to(root).as_posix()
        if action == "Create" and not dry_run and not conflicts:
            action = "Created"
        terminal.out.print(f"{action}  {relative}", markup=False, highlight=False, soft_wrap=True)
    if conflicts:
        if root / "AGENTS.override.md" in conflicts:
            terminal.message(
                "Codex reads AGENTS.override.md first. Merge its rules and move it aside.",
                tone="error",
            )
        terminal.message(
            "No files written. Review conflicting paths and merge changes manually.", tone="error"
        )
        raise typer.Exit(1)


def _add_app(root: Path, name: str, *, dry_run: bool) -> None:
    terminal = Terminal()
    try:
        changes = plan_app(root, name)
        rows: list[tuple[str, str]] = []
        for file in changes:
            action = "Updated" if file.exists() else "Created"
            rows.append(("Preview" if dry_run else action, file.relative_to(root).as_posix()))
        if not dry_run:
            with installation(terminal, "Creating app files", 1) as advance:
                write_new_files(changes)
                advance("App files are ready")
    except (ValueError, OSError, ParseError) as exc:
        failed(exc)
    output = table(("Action", "File"), rows, title=f"App · {name}")
    terminal.out.print(output)


def _add_tools(root: Path, tools: list[DevelopmentTool], *, dry_run: bool) -> None:
    terminal = Terminal()
    manifest = root / "pyproject.toml"
    try:
        original = manifest.read_text(encoding="utf-8")
        updated = plan_tool_groups(original, tools)
        if not dry_run:
            label = f"Preparing tools: {', '.join(tools)}"
            with installation(terminal, label, 3) as advance:
                diagnostics = install_tools(root, tools, updated, advance)
                advance("Saving tool settings")
                save_tool_groups(manifest, original, updated)
                advance("Development tools are ready")
            if diagnostics:
                terminal.err.print(diagnostics, markup=False, highlight=False, soft_wrap=True)
    except CalledProcessError as exc:
        details = exc.stderr or exc.stdout
        if isinstance(details, bytes):
            details = details.decode(errors="replace")
        if isinstance(details, str) and details.strip():
            details_text = details.strip()
            terminal.err.print(details_text, markup=False, highlight=False, soft_wrap=True)
        terminal.message(f"Tool installation failed with exit code {exc.returncode}.", tone="error")
        raise typer.Exit(1) from exc
    except (ValueError, OSError, ParseError) as exc:
        failed(exc)
    if updated != original:
        action = "Preview" if dry_run else "Updated"
        title = "Tool installation preview" if dry_run else "Installed development tools"
        output = table(("Action", "File"), [(action, manifest.name)], title=title)
        terminal.out.print(output)
    for tool in tools:
        if dry_run:
            terminal.message(f"Will install {tool} in .papilio/tools/")
        else:
            terminal.message(f"{tool} is ready. Run papilio tool {tool} --help", tone="success")
