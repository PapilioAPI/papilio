"""Stage project edits and restore the previous files if replacement fails."""

from collections.abc import Iterable, Mapping
from pathlib import Path
from shutil import copy2, copymode
from tempfile import TemporaryDirectory


def check_path(root: Path, path: Path) -> None:
    relative = path.relative_to(root)
    if ".." in relative.parts:
        raise ValueError(f"Expected a regular project path: {relative}.")
    # Inspect only the path inside the project, including dangling links.
    while path != root:
        if path.is_symlink():
            raise ValueError(f"Expected a regular project path: {relative}.")
        path = path.parent


def _stage(root: Path, directory: Path, changes: Mapping[Path, str]) -> dict[Path, Path]:
    staged: dict[Path, Path] = {}
    for path, text in changes.items():
        check_path(root, path)
        target = directory / path.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        if path.exists():
            if not path.stat().st_mode & 0o222:
                raise PermissionError(f"Read-only project file: {path.relative_to(root)}.")
            copymode(path, target)
        staged[path] = target
    return staged


def _create_parents(directory: Path, created: list[Path]) -> None:
    if directory.exists():
        return
    _create_parents(directory.parent, created)
    directory.mkdir()
    created.append(directory)


def _replace(staged: Mapping[Path, Path], originals: Mapping[Path, Path]) -> None:
    created: list[Path] = []
    written: list[Path] = []
    try:
        for path, target in staged.items():
            _create_parents(path.parent, created)
            target.replace(path)
            written.append(path)
    except OSError:
        # Keep the reset backup intact even when the last replacement fails.
        for path in reversed(written):
            if path in originals:
                copy2(originals[path], path)
            else:
                path.unlink(missing_ok=True)
        for directory in reversed(created):
            directory.rmdir()
        raise


def backup_files(root: Path, paths: Iterable[Path], directory: Path) -> dict[Path, Path]:
    originals: dict[Path, Path] = {}
    for path in paths:
        check_path(root, path)
        if path.exists():
            destination = directory / path.relative_to(root)
            destination.parent.mkdir(parents=True, exist_ok=True)
            copy2(path, destination)
            originals[path] = destination
    return originals


def apply_changes(
    root: Path, changes: Mapping[Path, str], *, originals: Mapping[Path, Path] | None = None
) -> None:
    """Reuse a persistent reset backup or keep originals just for this operation."""
    with TemporaryDirectory(prefix=".papilio-add-", dir=root) as directory:
        stage = Path(directory)
        staged = _stage(root, stage / "new", changes)
        if originals is None:
            originals = backup_files(root, changes, stage / "old")
        _replace(staged, originals)
