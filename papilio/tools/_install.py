"""Install development tools against a candidate manifest before saving it."""

import subprocess
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from venv import EnvBuilder

from .._internal._files import rewrite
from ..install._run import environment
from ._environment import executable
from ._groups import DevelopmentTool


def install_tools(
    root: Path, tools: list[DevelopmentTool], candidate: str, advance: Callable[[str], None]
) -> str:
    python = executable(root, "python")
    if python.parent.is_symlink():
        raise ValueError("Refusing a linked tools directory.")
    if not python.is_file() or not executable(root, "pip").is_file():
        EnvBuilder(with_pip=True).create(python.parent.parent)

    pip = [str(python), "-m", "pip", "--disable-pip-version-check", "install", "--quiet"]
    env = environment()
    env["PIP_REQUIRE_VIRTUALENV"] = "1"
    with TemporaryDirectory(prefix="papilio-tools-") as directory:
        manifest = Path(directory) / "pyproject.toml"
        manifest.write_text(candidate, encoding="utf-8")
        groups = [arg for tool in tools for arg in ("--group", f"{manifest}:{tool}")]
        logs: list[str] = []
        for label, args in (("Preparing pip", ["pip>=25.1"]), ("Installing tool packages", groups)):
            advance(label)
            result = subprocess.run(
                [*pip, *args],
                cwd=root,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                errors="replace",
            )
            logs.extend(line.strip() for line in (result.stdout, result.stderr) if line.strip())
    for tool in tools:
        if not executable(root, tool).is_file():
            raise ValueError(f"The {tool} dependency group did not install its executable.")
    return "\n".join(logs)


def save(manifest: Path, original: str, candidate: str) -> None:
    if candidate != original:
        rewrite(manifest, original, candidate)
    elif manifest.is_symlink() or manifest.read_bytes() != original.encode():
        raise ValueError("pyproject.toml changed during tool installation.")
