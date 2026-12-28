"""Execute a reviewed plan in the project directory."""

import os
import re
import subprocess
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path

from .._internal._files import rewrite, writing
from ..integrations._project import MANIFEST
from ._resolve import Installation
from .managers import Command

URL = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://\S+")


@contextmanager
def protect_lock(path: Path | None, locked: bool) -> Generator[None, None, None]:
    if path is None:
        yield
        return
    if path.is_symlink():
        raise ValueError(f"Refusing a linked {path.name}.")
    before = path.read_bytes() if path.exists() else None
    try:
        yield
        if locked and path.read_bytes() != before:
            raise ValueError(f"{path.name} changed during a locked installation.")
    except BaseException:
        if path.is_symlink():
            raise ValueError(f"Refusing to restore a linked {path.name}.")
        if before is None:
            path.unlink(missing_ok=True)
        elif not path.exists():
            path.write_bytes(before)
        else:
            current = path.read_bytes()
            if current != before:
                expected = current.decode()
                original = before.decode()
                rewrite(path, expected, original)
        raise


def environment() -> dict[str, str]:
    env = os.environ.copy()
    # Do not let an activated generator environment capture the project install.
    env.pop("VIRTUAL_ENV", None)
    env.pop("CONDA_PREFIX", None)
    env.pop("PYTHONPATH", None)
    for key in ("PDM_PROJECT", "UV_PROJECT", "PIP_TARGET", "PIP_PREFIX", "PIP_USER"):
        env.pop(key, None)
    env["PDM_NON_INTERACTIVE"] = "1"
    return env


def execute(
    command: Command,
    root: Path,
    output: Callable[[str], None],
    *,
    env: dict[str, str] | None = None,
) -> None:
    with subprocess.Popen(
        command,
        cwd=root,
        env=env if env is not None else environment(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    ) as process:
        assert process.stdout is not None
        try:
            for line in process.stdout:
                text = line.rstrip()
                message = URL.sub("<url>", text)
                output(message)
            code = process.wait()
        except BaseException:
            process.kill()
            raise
    if code:
        raise RuntimeError(
            f"Installation exited with status {code}. Check the environment before retrying."
        )


def run(installation: Installation, *, output: Callable[[str], None]) -> None:
    root = installation.root
    manifest = root / MANIFEST
    if manifest.is_symlink() or manifest.read_bytes() != installation.manifest.encode():
        raise ValueError("pyproject.toml changed after planning. Run install again.")
    with writing(root, installation.files, installation.originals):
        with protect_lock(installation.lock, installation.locked):
            for command in installation.commands:
                execute(command, root, output)
