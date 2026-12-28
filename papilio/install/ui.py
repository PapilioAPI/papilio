"""Render results separately from package manager diagnostics."""

from shlex import join

from papilio_cli import Terminal

from ._resolve import Installation
from ._run import URL


def show(terminal: Terminal, installation: Installation, *, dry_run: bool, json: bool) -> None:
    paths = sorted(str(path) for path in installation.files)
    lock = installation.lock.name if installation.lock else None
    dependencies = [URL.sub("<url>", item) for item in installation.dependencies]
    commands = [[URL.sub("<url>", arg) for arg in step] for step in installation.commands]
    if json:
        terminal.json(
            {
                "root": str(installation.root),
                "manager": installation.manager.value,
                "dry_run": dry_run,
                "locked": installation.locked,
                "lockfile": lock,
                "commands": commands,
                "files": paths,
                "requirements": dependencies,
            }
        )
        return
    if not dry_run:
        terminal.out.print(
            f"Installed with {installation.manager.value} in {installation.root}", markup=False
        )
        return
    terminal.out.print(f"Preview in {installation.root}", markup=False)
    for item in dependencies:
        terminal.out.print(f"  Require {item}", markup=False, soft_wrap=True)
    for path in paths:
        terminal.out.print(f"  Edit {path}", markup=False)
    for step in commands:
        terminal.out.print(f"  $ {join(step)}", markup=False, soft_wrap=True)
