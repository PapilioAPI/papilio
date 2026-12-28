"""Project-local agent instructions, reusable skills and explicit execution."""

import re
import sys
from pathlib import Path
from typing import Annotated

import typer
from papilio_cli import Terminal

from .._internal._files import apply
from .._internal._terminal import report
from ..project._manifest import read_apps
from ._profiles import PROFILES, guidance, preview, selection

agent = typer.Typer(no_args_is_help=True, help="Prepare and review scoped agent work.")
Json = Annotated[bool, typer.Option("--json")]
Dry = Annotated[bool, typer.Option("--dry-run")]


def agents(
    names: Annotated[list[str] | None, typer.Argument()] = None,
    path: Path = Path("."),
    dry_run: Dry = False,
    json: Json = False,
    skills: Annotated[bool, typer.Option("--skills", help="Also install workflow skills.")] = False,
) -> None:
    """Add instructions for selected clients without running them."""
    if not names:
        typer.echo("Usage: papilio add agents NAME ...", err=True)
        raise typer.Exit(1)
    try:
        root = path.absolute()
        read_apps(root, None, None)
        chosen = selection(names)
        files = guidance(chosen)
        if skills:
            from ._skills import skill_files

            extra = skill_files(chosen)
            files.update(extra)
        actions = preview(root, files, chosen)
        conflicts = "Conflict" in actions.values()
        if not dry_run and not conflicts:
            apply(root, files, dry_run=False)
        if json:
            Terminal().json(
                {"dry_run": dry_run, "actions": {str(k): v for k, v in actions.items()}}
            )
        else:
            for item, action in actions.items():
                if action == "Create" and not dry_run and not conflicts:
                    action = "Created"
                typer.echo(f"{action}  {item}")
        if conflicts:
            paths = ", ".join(str(p) for p, action in actions.items() if action == "Conflict")
            raise ValueError(f"Review and merge these conflicts: {paths}")
    except (ValueError, OSError) as exc:
        raise report(exc) from exc


@agent.command("list")
def listing(json: Json = False) -> None:
    """Show supported instruction files without probing client installations."""
    rows = {name: profile.entry for name, profile in PROFILES.items()}
    if json:
        Terminal().json(rows)
    else:
        for name, entry in rows.items():
            typer.echo(f"{name:<12} {entry}")


@agent.command()
def doctor(
    name: Annotated[str | None, typer.Argument()] = None,
    path: Path = Path("."),
    json: Json = False,
) -> None:
    """Inspect guidance and optional local binaries without opening a session."""
    from subprocess import TimeoutExpired

    from ._clients import RUNNERS, executable, version

    try:
        root = path.absolute()
        read_apps(root, None, None)
        chosen = selection([name]) if name else list(PROFILES)
        rows: dict[str, dict[str, str]] = {}
        for item in chosen:
            entry = PROFILES[item].entry
            source = root / entry
            present = source.is_file() and not source.is_symlink()
            state = "present" if present else "missing"
            if item == "codex" and (root / "AGENTS.override.md").exists():
                state = "overridden"
            binary = executable(item)
            installed = ""
            if binary and item in RUNNERS:
                try:
                    installed = version(binary)
                except (OSError, TimeoutExpired, ValueError):
                    installed = "probe failed"
            rows[item] = {
                "entry": entry,
                "instructions": state,
                "binary": binary,
                "mode": "native" if item in RUNNERS else "handoff",
                "version": installed,
                "authentication": "unchecked",
            }
            if not json:
                typer.echo(f"{item:<12} {entry} ({state})  {installed or binary or 'handoff'}")
        if json:
            Terminal().json(rows)
    except (OSError, ValueError) as exc:
        raise report(exc) from exc


@agent.command()
def skills(json: Json = False) -> None:
    """List reusable workflows available through add agents --skills."""
    from ._skills import SKILLS, workflow

    rows = {name: workflow(name).splitlines()[0] for name in SKILLS}
    if json:
        Terminal().json(rows)
    else:
        for name, description in rows.items():
            typer.echo(f"{name:<12} {description}")


@agent.command("prompt", help="Export a workflow as text without starting a client.")
@agent.command("plan", help="Save a scoped local plan and show its ID for explicit execution.")
def prepare(
    ctx: typer.Context,
    action: Annotated[str, typer.Argument()],
    target: Annotated[str, typer.Argument()] = "",
    app: str = "",
    client: Annotated[str, typer.Option("--agent")] = "",
    request: str = "",
    file: Annotated[
        Path | None, typer.Option("--file", help="Request file or - for stdin.")
    ] = None,
    update_report: Annotated[Path | None, typer.Option("--report")] = None,
    instance: str = "",
    path: Path = Path("."),
    json: Json = False,
) -> None:
    from ._plan import prepare as brief_for

    if file and request:
        raise typer.BadParameter("Choose --request or --file.")
    try:
        if file:
            request = sys.stdin.read() if file == Path("-") else file.read_text(encoding="utf-8")
        root = path.absolute()
        brief = brief_for(root, action, target, app, client, request, update_report, instance)
        if ctx.info_name == "prompt":
            if json:
                Terminal().json(
                    {"client": brief.client, "prompt": brief.prompt, "scope": brief.scope}
                )
            else:
                typer.echo(brief.prompt, nl=False)
            return
        from ._runs import create

        run = create(root, brief)
        if json:
            Terminal().json(
                {**run.summary(), "prompt": brief.prompt, "inputs": sorted(run.baseline)}
            )
        else:
            typer.echo(brief.prompt)
            typer.echo(f"Client: {brief.client}   Inputs: {len(run.baseline)}   Plan: {run.id}")
            typer.echo("Running may send context to the selected provider and incur charges.")
            typer.echo("Review the diff before applying. No client has started.")
    except (OSError, ValueError) as exc:
        raise report(exc) from exc


def show_run(summary: dict[str, object], output: str, machine: bool) -> None:
    if machine:
        Terminal().json({**summary, "output": output})
        return
    title = "{id}  {client}  {status}".format(**summary)
    typer.echo(title)
    for key in ("workspace", "version", "session", "files", "checks"):
        if summary[key]:
            typer.echo(f"{key}  {summary[key]}")
    if output:
        clean = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", output)
        typer.echo(clean)


@agent.command("run", help="Execute one approved plan in a separate workspace.")
@agent.command("resume", help="Continue the exact recorded client session.")
@agent.command("status", help="Inspect local state without contacting a provider.")
@agent.command("cancel", help="Ask the active runner to stop its own child process.")
@agent.command("diff", help="Review the proposed project changes.")
@agent.command("apply", help="Apply the reviewed proposal if inputs still match.")
def operation(
    ctx: typer.Context,
    identifier: Annotated[str, typer.Argument()],
    path: Path = Path("."),
    json: Json = False,
    jsonl: Annotated[bool, typer.Option("--jsonl")] = False,
) -> None:
    from subprocess import TimeoutExpired

    from ._runs import Run, opened, start

    action = ctx.info_name or ""
    terminal = Terminal()

    def emit(run: Run, output: str = "") -> None:
        summary = run.summary()
        show_run(summary, output, json or jsonl)

    notify = None if json else emit

    try:
        root = path.absolute()
        with opened(root, identifier, action) as run:
            output = ""
            if action in {"run", "resume"}:
                output = start(run, action == "resume", notify)
            elif action == "cancel":
                run.cancel()
            elif action in {"diff", "apply"}:
                output = run.inspect(action == "apply")
            emit(run, output)
    except (OSError, ValueError, TimeoutExpired, SyntaxError, KeyError, TypeError) as exc:
        if json or jsonl:
            terminal.json({"id": identifier, "error": str(exc)})
            raise typer.Exit(1) from exc
        raise report(exc) from exc
