"""Three-way merge only the runtime files owned by the generator."""

from pathlib import Path
from tomllib import loads

from merge3 import Merge3

from ..install.managers import Manager
from ..integrations._project import MANIFEST, project_options
from ..integrations._render import render
from ..integrations._select import combine
from ..project._history import HISTORY, history, managed, snapshot
from ..project._new import project_files
from ._plan import Plan


def merge(base: str, local: str, proposed: str) -> str | None:
    if base == local or local == proposed:
        return proposed
    if base == proposed:
        return local
    lines: list[str] = []
    original = base.splitlines(True)
    current = local.splitlines(True)
    incoming = proposed.splitlines(True)
    changes = Merge3(original, current, incoming)
    for group in changes.merge_groups():
        if group[0] == "conflict":
            return None
        lines.extend(group[1])
    return "".join(lines)


def templates(plan: Plan, *, adopt: bool) -> None:
    doc = loads(plan.inputs[MANIFEST])
    options, choices = project_options(doc)
    if options["library"]:
        raise ValueError("A library has no runtime templates.")
    package = options["package"]
    manager = Manager(options["manager"])
    desired = project_files(package, manager, library=False)
    slots = combine(choices, [])
    discovery = options.get("discovery", {})
    runtime = render(package, slots, discovery)
    desired.update(runtime.files)
    desired = managed(desired, options)
    record = plan.root / HISTORY
    if record.is_symlink() or record.parent.is_symlink():
        raise ValueError("Refusing linked template history.")
    if record.exists():
        if adopt:
            raise ValueError("This project already has a baseline.")
        plan.inputs[HISTORY] = record.read_bytes().decode()
        previous = history(plan.inputs[HISTORY])
    elif adopt:
        previous = {}
    else:
        plan.blocked.append("Missing template history. Review exact matches with --adopt.")
        return

    paths = {path.as_posix(): path for path in desired}
    for name in previous.keys() - paths.keys():
        plan.blocked.append(f"{name} moved or retired. Review manually.")
    changed = False
    for name, path in paths.items():
        base = previous[name]["base"] if name in previous else None
        proposed = desired[path]
        if proposed != base:
            changed = True
        review_file(plan, path, proposed, base, adopt)
    if not plan.blocked and (adopt or changed):
        plan.files[HISTORY] = snapshot(desired, options)


def review_file(plan: Plan, path: Path, proposed: str, base: str | None, adopt: bool) -> None:
    target = plan.root / path
    if target.is_symlink() or any((plan.root / p).is_symlink() for p in path.parents):
        raise ValueError(f"Refusing a linked template path: {path}")
    if not target.exists():
        if base is not None or adopt:
            plan.blocked.append(f"{path} was deleted or moved locally.")
        else:
            plan.files[path] = proposed
        return
    local = plan.inputs[path] = target.read_bytes().decode()
    if local == proposed:
        return
    if base is None:
        plan.blocked.append(f"{path} has no matching baseline.")
        return
    merged = merge(base, local, proposed)
    if merged is None:
        plan.blocked.append(f"Conflicting edits in {path}.")
    elif merged != local:
        plan.files[path] = merged
