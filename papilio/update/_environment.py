"""Read installed metadata without importing the project or its dependencies."""

import json
import os
import sysconfig
from dataclasses import dataclass
from importlib.metadata import distributions
from pathlib import Path
from typing import Any

from packaging.utils import canonicalize_name
from packaging.version import Version

from ..install._run import environment

PYTHON = Path(".venv", "Scripts/python.exe" if os.name == "nt" else "bin/python")


@dataclass(frozen=True)
class Environment:
    python: Path
    site: Path
    markers: dict[str, str]
    versions: dict[str, str]
    local: set[str]


def interpreter(root: Path) -> tuple[Path, dict[str, str]]:
    venv = root / ".venv"
    config = venv / "pyvenv.cfg"
    python = root / PYTHON
    if not python.is_file() or not config.is_file():
        raise ValueError("Update needs a project .venv. Run papilio install first.")
    settings: dict[str, str] = {}
    for line in config.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        settings[key.strip()] = value.strip()
    # uv uses version_info, while venv and virtualenv supply version.
    value = settings.get("version") or settings.get("version_info")
    if not value:
        raise ValueError(f"Missing Python version in {config}.")
    version = Version(value)
    short = f"{version.major}.{version.minor}"
    implementation = settings.get("implementation", "CPython")
    full = str(version)
    implementation_name = implementation.lower()
    markers = dict(
        python_version=short,
        python_full_version=full,
        implementation_name=implementation_name,
        implementation_version=full,
        platform_python_implementation=implementation,
    )
    paths = {"base": str(venv), "platbase": str(venv), "py_version_short": short}
    purelib = sysconfig.get_path("purelib", "venv", vars=paths)
    site = Path(purelib)
    if not site.is_dir():
        raise ValueError(f"Cannot locate installed packages in {venv}.")
    return site, markers


def inspect(root: Path) -> Environment:
    site, markers = interpreter(root)
    versions: dict[str, str] = {}
    local: set[str] = set()
    for dist in distributions(path=[str(site)]):
        name = canonicalize_name(dist.name)
        versions[name] = dist.version
        origin: dict[str, Any] = json.loads(dist.read_text("direct_url.json") or "{}")
        if "dir_info" in origin or "vcs_info" in origin:
            local.add(name)
    return Environment(root / PYTHON, site, markers, versions, local)


def isolated(root: Path, python: Path) -> dict[str, str]:
    env = environment()
    venv = str(root / ".venv")
    executable = str(python)
    project_python = str(root / PYTHON)
    env.update(
        UV_PROJECT_ENVIRONMENT=venv,
        UV_PYTHON=executable,
        POETRY_VIRTUALENVS_CREATE="true",
        POETRY_VIRTUALENVS_IN_PROJECT="true",
        PDM_IGNORE_ACTIVE_VENV="true",
        PDM_PYTHON=project_python,
        PDM_CHECK_UPDATE="false",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
    )
    return env
