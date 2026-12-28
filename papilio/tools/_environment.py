"""Run native development commands outside the application's environment."""

import os
import subprocess
from pathlib import Path

from ._groups import DevelopmentTool


def executable(root: Path, name: str) -> Path:
    base = root / ".papilio/tools"
    if base.parent.is_symlink() or base.is_symlink():
        raise ValueError("Refusing a linked tools environment.")
    if os.name == "nt":
        return base / "Scripts" / f"{name}.exe"
    return base / "bin" / name


def run_tool(root: Path, tool: DevelopmentTool, args: list[str]) -> int:
    binary = executable(root, tool)
    if not binary.is_file():
        raise ValueError(f"{tool} is missing. Run papilio add tool {tool}.")
    env = os.environ.copy()
    if tool is DevelopmentTool.GRAPHIFY:
        env["GRAPHIFY_NO_AUTO_REFRESH"] = "1"
    result = subprocess.run([binary, *args], cwd=root, env=env)
    code = result.returncode
    return code if code >= 0 else 128 - code
