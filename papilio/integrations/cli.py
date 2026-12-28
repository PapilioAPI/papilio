"""CLI selection only. Installing a project is a separate command."""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal

import typer

from .._internal._files import apply
from .._internal._terminal import report, show
from ._catalog import catalog, package_requirement, packages
from ._select import Choice, select

Dry = Annotated[bool, typer.Option("--dry-run")]
Json = Annotated[bool, typer.Option("--json")]
Name = Annotated[str, typer.Option("--name", help="Independent named instance.")]


def change(root: Path, choices: list[Choice], deps: list[str], dry: bool, json: bool) -> None:
    from ._project import plan

    try:
        files, previous = plan(root, choices, deps)
        planned = apply(root, files, dry_run=dry, originals=previous)
        show(root, planned, dry_run=dry, json=json)
    except (OSError, ValueError, KeyError) as exc:
        raise report(exc) from exc


def add_one(key: str, path: Path, dry: bool, json: bool, name: str = "", results: str = "") -> None:
    try:
        choice = select(key, name, results)
    except ValueError as exc:
        raise report(exc) from exc
    root = path.absolute()
    change(root, [choice], [], dry, json)


def tasks(
    engine: Literal["taskiq", "celery"],
    broker: Annotated[str, typer.Option("--broker")],
    name: Name = "",
    results: str = "",
    path: Path = Path("."),
    dry_run: Dry = False,
    json: Json = False,
) -> None:
    """Configure a task engine with an explicit transport."""
    add_one(f"tasks:{engine}:{broker}", path, dry_run, json, name, results)


def stream(
    broker: str,
    name: Name = "",
    results: str = "",
    path: Path = Path("."),
    dry_run: Dry = False,
    json: Json = False,
) -> None:
    """Configure a FastStream transport or its PostgreSQL outbox."""
    key = "outbox:postgres" if broker == "outbox" else f"stream:{broker}"
    add_one(key, path, dry_run, json, name, results)


def platform(
    name: str,
    config: Annotated[bool, typer.Option("--config")] = False,
    path: Path = Path("."),
    dry_run: Dry = False,
    json: Json = False,
) -> None:
    """Add a custom provider with optional typed configuration."""
    key = "platform:config" if config else "platform:provider"
    add_one(key, path, dry_run, json, name)


def package(
    name: str,
    extra: Annotated[list[str] | None, typer.Option("--extra")] = None,
    path: Path = Path("."),
    dry_run: Dry = False,
    json: Json = False,
) -> None:
    """Declare a Papilio distribution without generating a runtime."""
    try:
        dependency = package_requirement(name, extra or [])
    except ValueError as exc:
        raise report(exc) from exc
    root = path.absolute()
    change(root, [], [dependency], dry_run, json)


def register(add: typer.Typer) -> None:
    add.command()(tasks)
    add.command()(stream)
    add.command()(platform)
    add.command()(package)
    for group, default in {
        "api": ...,
        "db": ...,
        "auth": "bearer",
        "ratelimit": ...,
        "bot": "aiogram",
        "storage": ...,
        "cache": "memory",
        "redis": "client",
        "es": "client",
        "ts": "client",
        "neo4j": "client",
        "qdrant": "client",
        "chroma": "client",
        "httpx": "client",
        "aiohttp": "client",
        "grpc": "client",
        "security": "passwords",
    }.items():
        handler = command(group, default)
        add.command(group, help=f"Configure {group}. See papilio list {group} for choices.")(
            handler
        )


def command(group: str, default: Any) -> Callable[..., None]:
    def choose(
        variant: Annotated[str, typer.Argument()] = default,
        path: Path = Path("."),
        dry_run: Dry = False,
        json: Json = False,
    ) -> None:
        add_one(f"{group}:{variant}", path, dry_run, json)

    def named(
        variant: Annotated[str, typer.Argument()] = default,
        name: Name = "",
        path: Path = Path("."),
        dry_run: Dry = False,
        json: Json = False,
    ) -> None:
        add_one(f"{group}:{variant}", path, dry_run, json, name)

    return named if group in {"bot", "storage"} else choose


def listing(group: Annotated[str | None, typer.Argument()] = None, json: Json = False) -> None:
    """List available runtime choices and package extras."""
    from papilio_cli import Terminal
    from rich.table import Table

    rows: dict[str, list[str]] = {}
    for item in catalog().values():
        key, variant = item.group, item.variant
        if key == "outbox":
            key, variant = "stream", "outbox"
        elif key == "tasks":
            variant = variant.replace(":", " --broker ")
        elif key == "platform":
            variant = "NAME --config" if variant == "config" else "NAME"
        rows.setdefault(key, []).append(variant)
    distributions = packages()
    rows.update(distributions)
    if group:
        if group not in rows:
            error = ValueError(f"Unknown group: {group}")
            raise report(error)
        rows = {group: rows[group]}
    terminal = Terminal()
    if json:
        terminal.json(rows)
        return
    table = Table("Integration or distribution", "Variants or optional extras")
    for key in sorted(rows):
        variants = ", ".join(rows[key])
        table.add_row(key, variants)
    terminal.out.print(table)
