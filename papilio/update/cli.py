"""Review a project upgrade before changing its files or environment."""

from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Annotated, Any

if TYPE_CHECKING:
    from ._plan import Plan

import typer
from papilio_cli import Terminal


def update(
    packages: Annotated[list[str] | None, typer.Argument(help="Direct dependency names.")] = None,
    path: Path = Path("."),
    templates: Annotated[
        bool, typer.Option("--templates", help="Review generated runtime files.")
    ] = False,
    adopt: Annotated[
        bool, typer.Option("--adopt", help="Record an exactly matching runtime.")
    ] = False,
    diff: Annotated[bool, typer.Option("--diff", help="Include a unified file diff.")] = False,
    check: Annotated[
        bool, typer.Option("--check", help="Exit 1 when changes are available.")
    ] = False,
    apply: Annotated[
        bool, typer.Option("--apply", help="Verify and apply reviewed changes.")
    ] = False,
    verify: Annotated[
        bool, typer.Option("--verify", help="Run checks on disposable copies.")
    ] = False,
    json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Preview dependency updates or merge runtime templates separately."""
    from ..install._run import URL
    from ..integrations._project import MANIFEST
    from ._plan import Plan

    if (apply and check) or (templates and packages) or (adopt and not templates):
        raise typer.BadParameter("Use --apply or --check. Use --templates [--adopt] without names.")
    terminal = Terminal()
    root = path.absolute()
    try:
        if root.is_symlink() or (root / MANIFEST).is_symlink():
            raise ValueError("Refusing a linked project or pyproject.toml.")
        plan = Plan(root, {MANIFEST: (root / MANIFEST).read_bytes().decode()})
        with TemporaryDirectory(prefix="papilio-update-") as directory:
            work = Path(directory)
            if templates:
                from ._templates import templates as review

                review(plan, adopt=adopt)
            else:
                from ._environment import inspect
                from ._versions import resolve

                env = inspect(root)
                resolve(plan, work, env, packages or [])
            pending = bool(plan.files or plan.install)
            if not plan.blocked and (verify or (apply and pending)):
                from ._verify import verify as run_checks

                run_checks(plan, work)
            if apply and pending and not plan.blocked:
                plan.apply()
            result = plan.preview(diff)
            result.update(applied=apply and pending and not plan.blocked, pending=pending)
    except (ValueError, KeyError, OSError, RuntimeError, SyntaxError, TimeoutExpired) as exc:
        detail = str(exc)
        message = URL.sub("<url>", detail)
        if json:
            terminal.json({"error": message})
        else:
            terminal.message(message, tone="error")
        raise typer.Exit(1) from exc
    if json:
        terminal.json(result)
    else:
        display(terminal, plan, result)
    if plan.blocked or (check and pending):
        raise typer.Exit(1)


def display(terminal: Terminal, plan: "Plan", result: dict[str, Any]) -> None:
    for item in plan.versions:
        line = "{kind}  {name}  {current} -> {selected}  {permitted}  {reason}".format(**item)
        terminal.out.print(line, markup=False)
    for field in ("files", "contracts", "blocked", "unknown", "checks"):
        for message in result[field]:
            terminal.out.print(f"{field}  {message}", markup=False)
    if "diff" in result:
        terminal.out.print(result["diff"], markup=False, soft_wrap=True)
    if not plan.blocked:
        terminal.out.print(
            "Applied." if result["applied"] else "Preview." if result["pending"] else "No changes."
        )
