"""Run the same checks against baseline and candidate copies of the project."""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from tomllib import loads

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from ..install._run import environment
from ..integrations._project import MANIFEST
from ._environment import PYTHON, inspect
from ._plan import Plan


def sources(plan: Plan) -> None:
    for folder, dirs, files in os.walk(plan.root):
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and d not in {"__pycache__", "build", "dist", "node_modules", "venv"}
        ]
        for name in files:
            path = Path(folder, name)
            if path.suffix not in {".py", ".pyi"} or path.is_symlink():
                continue
            relative = path.relative_to(plan.root)
            if relative not in plan.inputs:
                plan.inputs[relative] = path.read_bytes().decode()


def workspace(plan: Plan, root: Path) -> None:
    # Preserve untracked fixtures and resources. Do not copy environments or live settings.
    ignore = shutil.ignore_patterns(
        ".git",
        ".venv",
        "venv",
        ".env*",
        "config.yml",
        "node_modules",
        "__pycache__",
        "build",
        "dist",
        ".*_cache",
        "*.egg-info",
    )

    def excluded(folder: str, names: list[str]) -> set[str]:
        links = {name for name in names if Path(folder, name).is_symlink()}
        return links | ignore(folder, names)

    shutil.copytree(plan.root, root, ignore=excluded)
    for path, text in plan.inputs.items():
        if (root / path).read_bytes() != text.encode():
            raise ValueError(f"{path} changed before verification. Run update again.")


@dataclass
class Report:
    failed: list[str] = field(default_factory=list[str])
    contracts: dict[str, dict[str, str]] = field(default_factory=dict[str, dict[str, str]])


def checks(
    root: Path, python: Path, site: Path | None, commands: dict[str, tuple[str, ...]]
) -> Report:
    env = environment()
    env["PYTHONPATH"] = str(root) if site is None else os.pathsep.join((str(root), str(site)))
    env["PAPILIO_CONFIG"] = str(root / "config.example.yml")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = Report()
    output = root.parent / f"{root.name}.json"
    for name, args in commands.items():
        command = (str(python), *args)
        if name == "boot":
            command = (*command, str(output))
        process = subprocess.run(
            command,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=300,
        )
        if process.returncode:
            result.failed.append(name)
        elif name == "boot":
            data = output.read_bytes()
            result.contracts = json.loads(data)
    return result


def compare_contracts(plan: Plan, before: Report, after: Report) -> None:
    for section in sorted(before.contracts.keys() & after.contracts.keys()):
        old = before.contracts.get(section, {})
        new = after.contracts.get(section, {})
        for key in sorted(old.keys() | new.keys()):
            if old.get(key) == new.get(key):
                continue
            message = f"{section} {key}: {old.get(key, 'absent')} -> {new.get(key, 'absent')}"
            plan.contracts.append(message)
            if key in old or new[key].startswith("required "):
                plan.blocked.append(message)


def commands_for(plan: Plan, installed: dict[str, str]) -> dict[str, tuple[str, ...]]:
    doc = loads(plan.inputs[MANIFEST])
    commands: dict[str, tuple[str, ...]] = {"syntax": ("-m", "compileall", "-q", ".")}
    if not doc["tool"]["papilio"]["library"]:
        script = Path(__file__).with_name("_contracts.py")
        commands["boot"] = (str(script),)
    if any(p.match("test_*.py") or p.match("*_test.py") for p in plan.inputs):
        commands["pytest"] = ("-m", "pytest", "-q")
    else:
        plan.checks.append("Skipped pytest. No test files found.")
    for tool, args in (("ruff", ("check", ".")), ("pyright", ())):
        if tool in installed:
            commands[tool] = ("-m", tool, *args)
        else:
            plan.checks.append(f"Skipped {tool}. Not installed in the project.")
    system = doc.get("build-system", {})
    needs = {canonicalize_name(Requirement(r).name) for r in system.get("requires", [])}
    if "build" in installed and needs and needs.issubset(installed):
        commands["wheel"] = ("-m", "build", "--wheel", "--no-isolation")
    else:
        plan.checks.append("Skipped wheel. Local build tools or backend unavailable.")
    return commands


def verify(plan: Plan, work: Path) -> None:
    python = plan.root / PYTHON
    if not python.is_file():
        if plan.install:
            raise ValueError("Missing project interpreter.")
        for path, content in plan.files.items():
            if path.suffix == ".py":
                name = str(path)
                compile(content, name, "exec")
        plan.checks.append("Syntax only. No project environment for runtime checks.")
        return

    sources(plan)
    baseline = work / "baseline"
    candidate = work / "candidate"
    workspace(plan, baseline)
    shutil.copytree(baseline, candidate)
    for path, text in plan.files.items():
        dest = candidate / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = text.encode()
        dest.write_bytes(data)
    installed = inspect(plan.root)
    commands = commands_for(plan, installed.versions)
    before = checks(baseline, python, None, commands)
    target = work / PYTHON if (work / PYTHON).exists() else python
    overlay = work / "site" if (work / "site").exists() else None
    after = checks(candidate, target, overlay, commands)
    report_checks(plan, before, after, commands)


def report_checks(
    plan: Plan, before: Report, after: Report, commands: dict[str, tuple[str, ...]]
) -> None:
    if before.failed:
        plan.checks.append("Baseline failed " + ", ".join(before.failed))
    if after.failed:
        plan.blocked.append("Candidate failed " + ", ".join(after.failed))
    else:
        plan.checks.append("Candidate passed " + ", ".join(commands))
    if "boot" in commands and "boot" not in before.failed + after.failed:
        compare_contracts(plan, before, after)
        if "cli" not in before.contracts or "cli" not in after.contracts:
            plan.checks.append("Skipped CLI comparison. The runtime lacks create_cli().")
    elif "boot" in before.failed:
        plan.blocked.append("Baseline boot failed. Cannot compare runtime contracts.")
