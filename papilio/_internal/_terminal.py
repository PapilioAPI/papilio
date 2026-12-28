from pathlib import Path

import typer
from papilio_cli import Terminal

from ._files import Files


def report(error: Exception) -> typer.Exit:
    terminal = Terminal()
    message = str(error)
    terminal.message(message, tone="error")
    return typer.Exit(1)


def show(root: Path, planned: Files, *, dry_run: bool, json: bool) -> None:
    terminal = Terminal()
    paths = sorted(str(path) for path in planned)
    if json:
        terminal.json({"root": str(root), "dry_run": dry_run, "files": paths})
        return
    if not paths:
        terminal.out.print("Already up to date.")
        return
    action = "Would create" if dry_run else "Created"
    terminal.out.print(f"{action} {len(paths)} files in {root}", markup=False)
    for path in paths:
        terminal.out.print(path, markup=False, soft_wrap=True)
