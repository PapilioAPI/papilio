"""Preview starter changes and retain a recovery manifest for applied resets."""

from collections.abc import Mapping, Sequence
from json import dumps
from pathlib import Path
from tempfile import mkdtemp

from papilio._internal._changes import apply_changes, backup_files, check_path

from ._manifest import read_starter
from ._templates import platform_files


def plan_reset(root: Path, selected: Sequence[Path]) -> dict[Path, str]:
    starter = read_starter(root)
    base = root / "src" / starter.package
    if not (base / "bootstrap/discovery.py").is_file():
        raise ValueError("Compare bootstrap/discovery.py with a fresh project before resetting.")
    templates = platform_files(starter)
    unknown = [str(path) for path in selected if path not in templates]
    if unknown:
        raise ValueError(f"No starter platform template for {', '.join(unknown)}.")

    changes: dict[Path, str] = {}
    for relative in selected or templates:
        path = base / relative
        check_path(root, path)
        expected = templates[relative]
        if not path.exists() or path.read_bytes() != expected.encode():
            changes[path] = expected
    return changes


def _backup_directory(root: Path) -> Path:
    backups = root / ".papilio" / "backups"
    if backups.is_symlink() or backups.parent.is_symlink():
        raise ValueError("The backup directory must be a regular project path.")
    backups.mkdir(parents=True, exist_ok=True)
    directory = mkdtemp(prefix="platform-", dir=backups)
    return Path(directory)


def reset_platform(root: Path, changes: Mapping[Path, str]) -> Path:
    backup = _backup_directory(root)
    originals = backup_files(root, changes, backup)
    metadata = {
        "replaced": [path.relative_to(root).as_posix() for path in originals],
        "created": [path.relative_to(root).as_posix() for path in changes if path not in originals],
    }
    (backup / "manifest.json").write_text(dumps(metadata, indent=2) + "\n", encoding="utf-8")
    apply_changes(root, changes, originals=originals)
    return backup
