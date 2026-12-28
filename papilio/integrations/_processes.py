"""Manage shared Procfile entries for bots, workers and relays."""

from collections.abc import Mapping
from pathlib import Path

from ._templates import read_file


def add_processes(
    changes: dict[Path, str], base: Path, commands: Mapping[str, str], *, installed: bool
) -> None:
    procfile = base / "cli" / "Procfile"
    before = changes.get(procfile) or read_file(procfile)
    text = before
    existing = {line.partition(":")[0].strip(): line for line in text.splitlines()}
    for name, command in commands.items():
        line = f"{name}: {command}"
        if name not in existing:
            text = text.rstrip("\n") + "\n" + line + "\n"
        elif not installed and existing[name] != line:
            raise ValueError(f"Existing Procfile entry for {name}.")
    if text != before:
        changes[procfile] = text
