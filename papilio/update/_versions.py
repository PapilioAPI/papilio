"""Resolve a single targeted set within the project's declared bounds."""

import json
from collections import deque
from pathlib import Path
from tomllib import loads
from urllib.parse import urldefrag

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from ..install._run import execute
from ..install.managers import LOCKS, Manager, project_lock
from ..integrations._project import MANIFEST
from ._environment import Environment, interpreter, isolated
from ._plan import Plan


def run(args: tuple[str, ...], work: Path, python: Path) -> None:
    tail: deque[str] = deque(maxlen=6)
    try:
        environment = isolated(work, python)
        execute(args, work, tail.append, env=environment)
    except RuntimeError as exc:
        raise ValueError("Manager failed. " + " ".join(tail)) from exc


def targets(
    plan: Plan,
    requirements: list[Requirement],
    env: Environment,
    names: list[str],
) -> dict[str, Requirement]:
    requested = {canonicalize_name(name, validate=True) for name in names}
    missing = requested.difference(canonicalize_name(req.name) for req in requirements)
    if missing:
        unknown = sorted(missing)
        raise ValueError("Expected direct dependencies. Unknown " + ", ".join(unknown))
    selected: dict[str, Requirement] = {}
    for req in requirements:
        name = canonicalize_name(req.name)
        if requested and name not in requested:
            continue
        current = env.versions.get(name, "")
        if req.marker and not req.marker.evaluate(env.markers):
            reason = "inactive marker"
        elif req.url or name in env.local:
            reason = "direct, editable or VCS source"
        elif not current or not req.specifier.contains(current, prereleases=True):
            reason = "environment drift"
        elif any(s.operator in {"==", "==="} and "*" not in s.version for s in req.specifier):
            reason = "pinned"
        else:
            if name in selected:
                raise ValueError(f"Multiple active requirements for {name}.")
            selected[name] = req
            continue
        plan.versions.append(
            {
                "name": name,
                "current": current,
                "permitted": str(req.specifier),
                "selected": current,
                "reason": reason,
                "kind": "direct",
            }
        )
        if requested or reason == "environment drift":
            plan.blocked.append(f"{name} is blocked by {reason}.")
    return selected


def pip_update(
    plan: Plan, work: Path, env: Environment, selected: dict[str, Requirement]
) -> dict[str, str]:
    report = work / "pip.json"
    pip = (str(env.python), "-I", "-m", "pip", "install", "--no-input", "--only-binary=:all:")
    targets = [str(req) for req in selected.values()]
    run(
        (*pip, "--dry-run", "--upgrade", "--report", str(report), *targets),
        work,
        env.python,
    )
    versions = env.versions.copy()
    artifacts: list[str] = []
    data = report.read_bytes()
    for item in json.loads(data)["install"]:
        name = canonicalize_name(item["metadata"]["name"])
        versions[name] = item["metadata"]["version"]
        source = item["download_info"]
        digest = source["archive_info"]["hashes"]["sha256"]
        location = str(source["url"])
        url, _ = urldefrag(location)
        if not url.partition("?")[0].endswith(".whl"):
            raise ValueError(f"Expected a wheel for {name}.")
        artifacts.append(f"{name} @ {url}#sha256={digest}")
    if artifacts:
        # Keep private index locations out of argv and out of the review.
        wheels = work / "wheels.txt"
        requirements = "\n".join(artifacts)
        wheels.write_text(requirements, encoding="utf-8")
        plan.install = (*pip, "--no-deps", "-r", str(wheels))
    return versions


def resolve_lock(plan: Plan, work: Path, python: Path, manager: Manager, names: list[str]) -> str:
    """Let the manager write its native lock in a disposable project."""
    for name in ("uv.toml", "poetry.toml", "pdm.toml", ".python-version"):
        path = plan.root / name
        if path.is_symlink():
            raise ValueError(f"Refusing a linked {name}.")
        if path.is_file():
            plan.inputs[Path(name)] = path.read_bytes().decode()
    for path, content in plan.inputs.items():
        data = content.encode()
        (work / path).write_bytes(data)
    run((str(python), "-I", "-m", "venv", "--without-pip", ".venv"), work, python)
    command = lock_command(manager, names)
    run(command, work, python)
    return (work / LOCKS[manager]).read_bytes().decode()


def differences(
    plan: Plan,
    before: dict[str, str],
    after: dict[str, str],
    selected: dict[str, Requirement],
    direct: set[str],
) -> set[str]:
    changed = {n for n in before.keys() | after.keys() if before.get(n) != after.get(n)}
    for name in sorted(changed | selected.keys()):
        permitted = str(selected[name].specifier) if name in selected else ""
        plan.versions.append(
            {
                "name": name,
                "current": before.get(name, ""),
                "permitted": permitted,
                "selected": after.get(name, ""),
                "kind": "direct" if name in direct else "transitive",
                "reason": "",
            }
        )
    for name in sorted(changed & (direct - selected.keys())):
        plan.blocked.append(f"Unrequested change to {name}.")
    return changed


def resolve(plan: Plan, work: Path, env: Environment, names: list[str]) -> None:
    doc = loads(plan.inputs[MANIFEST])
    manager = Manager(doc["tool"]["papilio"]["manager"])
    requirements = [Requirement(r) for r in doc["project"]["dependencies"]]
    selected = targets(plan, requirements, env, names)
    direct: set[str] = {canonicalize_name(req.name) for req in requirements}
    lock = project_lock(plan.root, manager, manager != Manager.pip)
    before = env.versions
    if lock:
        before = check_lock(plan, lock, env, selected)
    if not selected or plan.blocked:
        return
    if lock:
        packages = list(selected)
        candidate = resolve_lock(plan, work, env.python, manager, packages)
        after = lock_versions(candidate)
        plan.files[Path(lock.name)] = candidate
    else:
        after = pip_update(plan, work, env, selected)
    changed = differences(plan, before, after, selected, direct)
    if not changed:
        plan.install = ()
        plan.files.clear()
        return
    for name in sorted(changed & env.local):
        plan.blocked.append(f"Local source changed for {name}.")
    if plan.blocked:
        return

    if lock:
        plan.install = sync(manager)
        run(plan.install, work, env.python)
        site, _ = interpreter(work)
    else:
        site = work / "site"
        run((*plan.install, "--target", str(site)), work, env.python)
    from ._impact import compare

    compare(plan, env.site, site, changed)


def sync(manager: Manager) -> tuple[str, ...]:
    if manager == Manager.uv:
        return ("uv", "sync", "--locked", "--inexact", "--no-install-project")
    if manager == Manager.poetry:
        return ("poetry", "install", "--no-interaction", "--no-root")
    return ("pdm", "install", "--check", "--no-self")


def lock_versions(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for entry in loads(text)["package"]:
        if "version" not in entry:
            continue
        name = canonicalize_name(entry["name"])
        if result.setdefault(name, entry["version"]) != entry["version"]:
            raise ValueError(f"{name} has multiple locked versions. Review its markers manually.")
    return result


def lock_command(manager: Manager, names: list[str]) -> tuple[str, ...]:
    if manager == Manager.uv:
        return ("uv", "lock", *(f"--upgrade-package={name}" for name in names))
    if manager == Manager.poetry:
        return ("poetry", "update", "--lock", "--no-interaction", *names)
    if manager == Manager.pdm:
        return ("pdm", "update", "--no-sync", "--update-reuse", *names)
    raise ValueError("pip does not maintain a project lock.")


def check_lock(
    plan: Plan, lock: Path, env: Environment, selected: dict[str, Requirement]
) -> dict[str, str]:
    text = plan.inputs[Path(lock.name)] = lock.read_bytes().decode()
    before = lock_versions(text)
    for name, value in before.items():
        if name in env.versions and env.versions[name] != value:
            plan.blocked.append(f"{name} installed {env.versions[name]}, locked {value}.")
    for name in selected.keys() - before.keys():
        plan.blocked.append(f"{name} is missing from {lock.name}.")
    return before
