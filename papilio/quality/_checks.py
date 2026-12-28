from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from subprocess import run
from sys import executable


class CheckTool(StrEnum):
    ALL = "all"
    RUFF = "ruff"
    PYRIGHT = "pyright"


def project_python(root: Path, override: Path | None = None) -> Path:
    if override is not None:
        return override.absolute()
    for path in (root / ".venv/bin/python", root / ".venv/Scripts/python.exe"):
        if path.is_file():
            return path
    return Path(executable)


def check_commands(
    root: Path,
    python: Path,
    paths: Sequence[Path],
    tool: CheckTool,
    *,
    fix: bool = False,
) -> list[list[str]]:
    if fix and tool is CheckTool.PYRIGHT:
        raise ValueError("--fix applies to Ruff.")
    scope = [str(path) for path in paths]
    commands: list[list[str]] = []
    if tool is not CheckTool.PYRIGHT:
        prefix = [str(python), "-m", "ruff"]
        options = ["--extend-exclude", ".papilio", "--force-exclude"]
        targets = scope or ["."]
        commands.append([*prefix, "check", *options, *(["--fix"] if fix else []), *targets])
        commands.append([*prefix, "format", *options, *([] if fix else ["--check"]), *targets])
    if tool is not CheckTool.RUFF:
        commands.append(
            [
                str(python),
                "-m",
                "pyright",
                "--project",
                str(root),
                "--pythonpath",
                str(python),
                *scope,
            ]
        )
    return commands


def run_checks(root: Path, commands: Sequence[Sequence[str]]) -> int:
    result = 0
    for command in commands:
        code = run(command, cwd=root, check=False).returncode
        result = max(result, code if code >= 0 else 128 - code)
    return result
