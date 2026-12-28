"""Restore selected runtime files from the project's recorded generation, not an upgrade."""

import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import mkdtemp
from tomllib import loads

from .._internal._files import Files, apply, check_path, new_files, writing
from ..integrations._project import MANIFEST, project_options
from ._history import HISTORY, history, managed
from ._runtime import runtime


@dataclass(frozen=True)
class Reset:
    files: Files
    originals: Files
    inputs: Files


def plan_reset(root: Path, selected: list[Path]) -> Reset:
    checked: set[Path] = set()
    for path in (MANIFEST, HISTORY):
        check_path(root, path, checked)
    inputs = {path: (root / path).read_bytes().decode() for path in (MANIFEST, HISTORY)}
    document = loads(inputs[MANIFEST])
    options, choices = project_options(document)
    output = runtime(options, choices)
    allowed = managed(output.files, options)
    previous = history(inputs[HISTORY])
    package = Path(options["package"])
    paths = dict.fromkeys(package / path for path in selected) if selected else allowed
    files: Files = {}
    originals: Files = {}
    for path in paths:
        name = path.as_posix()
        if path not in allowed or name not in previous:
            raise ValueError(f"No recorded platform template for {path}.")
        check_path(root, path, checked)
        content = previous[name]["base"]
        target = root / path
        if target.exists():
            if not target.is_file():
                raise ValueError(f"Expected a file: {path}")
            current = target.read_bytes().decode()
            if current == content:
                continue
            originals[path] = current
        files[path] = content
    return Reset(files, originals, inputs)


def backup_files(root: Path, changes: Reset) -> Path:
    backups = HISTORY.parent / "backups"
    checked: set[Path] = set()
    check_path(root, backups, checked)
    directory = root / backups
    directory.mkdir(exist_ok=True)
    name = mkdtemp(prefix="platform-", dir=directory)
    backup = Path(name)
    metadata = {
        "replaced": [path.as_posix() for path in changes.originals],
        "created": [p.as_posix() for p in changes.files if p not in changes.originals],
    }
    copies = changes.originals.copy()
    copies[Path("manifest.json")] = json.dumps(metadata, indent=2) + "\n"
    apply(backup, copies, dry_run=False)
    return backup


def reset_platform(root: Path, changes: Reset) -> Path | None:
    if not changes.files:
        return None
    checked: set[Path] = set()
    for path, original in changes.inputs.items():
        check_path(root, path, checked)
        if (root / path).read_bytes() != original.encode():
            raise ValueError(f"Concurrent edit: {path}")
    planned = new_files(root, changes.files, changes.originals)
    if planned != changes.files:
        raise ValueError("Platform files changed during review.")
    backup = backup_files(root, changes)
    with writing(root, planned, changes.originals):
        return backup
