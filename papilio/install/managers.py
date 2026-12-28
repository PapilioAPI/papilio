"""Translate installation choices into native argument vectors."""

import os
import sys
from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path


class Manager(StrEnum):
    pip = "pip"
    uv = "uv"
    poetry = "poetry"
    pdm = "pdm"


LOCKS = {Manager.uv: "uv.lock", Manager.poetry: "poetry.lock", Manager.pdm: "pdm.lock"}
Command = tuple[str, ...]


def project_lock(root: Path, manager: Manager, locked: bool) -> Path | None:
    if manager == Manager.pip and locked:
        raise ValueError("pip install cannot check a project lockfile.")
    target = root / LOCKS[manager] if manager in LOCKS else None
    if target and target.is_symlink():
        raise ValueError(f"Expected a regular {target.name} file.")
    if target and target.exists():
        if not target.is_file():
            raise ValueError(f"Expected a regular {target.name} file.")
        return target
    if locked and target:
        raise ValueError(f"Missing {target.name} for --locked.")
    for name in LOCKS.values():
        if (root / name).exists():
            raise ValueError(f"Found {name}. Select its manager or resolve the conflict.")
    return target


def pip_commands(
    root: Path, dependencies: tuple[str, ...], extras: tuple[str, ...], python: str | None
) -> list[Command]:
    venv = root / ".venv"
    executable = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    steps: list[Command] = []
    if venv.is_symlink() or (
        venv.exists() and not (executable.is_file() and (venv / "pyvenv.cfg").is_file())
    ):
        raise ValueError("Expected a project virtual environment in .venv.")
    if not venv.exists():
        steps.append((python or sys.executable, "-m", "venv", ".venv"))
    elif python:
        raise ValueError("pip uses the existing .venv. Use --python only when creating it.")
    target = f".[{','.join(extras)}]" if extras else "."
    args = [str(executable), "-m", "pip", "install", "--no-input", "-e", target]
    return [*steps, (*args, *dependencies)]


def commands(
    root: Path,
    manager: Manager,
    *,
    locked: bool,
    groups: tuple[str, ...],
    extras: tuple[str, ...],
    python: str | None,
    group_table: Mapping[str, Sequence[str | Mapping[str, str]]] | None = None,
) -> list[Command]:
    if manager == Manager.pip:
        # A fresh venv may ship pip older than 25.1. Resolve includes with PEP 735
        # and leave marker evaluation to pip in the target interpreter.
        from packaging.dependency_groups import resolve_dependency_groups

        try:
            dependencies = resolve_dependency_groups(group_table or {}, *groups)
        except ExceptionGroup as exc:
            raise ValueError(f"Invalid dependency groups: {', '.join(groups)}") from exc
        return pip_commands(root, dependencies, extras, python)
    if python and manager != Manager.uv:
        raise ValueError("Select Python with poetry env use or pdm use before installing.")
    if manager == Manager.uv:
        step = uv_sync(locked, groups, extras, python)
        return [step]
    if manager == Manager.poetry:
        return poetry_install(root, locked, groups, extras)
    args = ["pdm", "install"]
    if locked:
        args.append("--check")
    if groups:
        args.append("--dev")
    for group in (*groups, *extras):
        args.extend(("--group", group))
    return [tuple(args)]


def uv_sync(
    locked: bool, groups: tuple[str, ...], extras: tuple[str, ...], python: str | None
) -> Command:
    args = ["uv", "sync", "--inexact"]
    if locked:
        args.append("--locked")
    if python:
        args.extend(("--python", python))
    for group in groups:
        args.extend(("--group", group))
    for extra in extras:
        args.extend(("--extra", extra))
    return tuple(args)


def poetry_install(
    root: Path, locked: bool, groups: tuple[str, ...], extras: tuple[str, ...]
) -> list[Command]:
    args = ["poetry", "install", "--no-interaction"]
    for group in groups:
        args.extend(("--with", group))
    for extra in extras:
        args.extend(("--extras", extra))
    if not locked and (root / "poetry.lock").is_file():
        # Poetry 2 preserves locked versions and refreshes stale manifests.
        return [("poetry", "lock", "--no-interaction"), tuple(args)]
    return [tuple(args)]
