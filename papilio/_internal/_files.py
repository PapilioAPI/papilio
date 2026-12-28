"""Preflight edits and preserve existing content and permissions on rollback."""

from collections.abc import Generator
from contextlib import contextmanager
from os import fchmod, replace
from pathlib import Path
from tempfile import NamedTemporaryFile

Files = dict[Path, str]


def check_path(root: Path, relative: Path, checked: set[Path]) -> None:
    path = root / relative
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Outside the project: {relative}")
    for parent in path.parents:
        if parent in checked:
            break
        checked.add(parent)
        if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
            raise ValueError(f"Unsafe directory: {parent}")
        if parent == root:
            break
    if path.is_symlink():
        raise ValueError(f"Refusing a symbolic link: {path}")


def new_files(root: Path, files: Files, originals: Files) -> Files:
    """Preflight every target before preview or creation."""
    planned: Files = {}
    checked: set[Path] = set()
    for relative, content in files.items():
        path = root / relative
        check_path(root, relative, checked)
        if path.exists():
            if not path.is_file():
                raise ValueError(f"Expected a file: {path}")
            current = path.read_bytes()
            if current == content.encode():
                continue
            if relative not in originals or current != originals[relative].encode():
                raise ValueError(f"Existing file differs: {path}")
        elif relative in originals:
            raise ValueError(f"Missing managed file: {path}")
        planned[relative] = content
    return planned


def apply(root: Path, files: Files, *, dry_run: bool, originals: Files | None = None) -> Files:
    previous = originals or {}
    planned = new_files(root, files, previous)
    if dry_run:
        return planned
    with writing(root, planned, previous):
        return planned


def rewrite(path: Path, expected: str, content: str) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            data = content.encode()
            stream.write(data)
            stream.flush()
            fd = stream.fileno()
            fchmod(fd, path.stat().st_mode & 0o777)
            if path.is_symlink() or path.read_bytes() != expected.encode():
                raise ValueError(f"Concurrent edit: {path}")
            replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def writing(root: Path, files: Files, originals: Files) -> Generator[None, None, None]:
    """Keep the rollback window open until the caller finishes its operation."""
    changed: list[Path] = []
    created: list[Path] = []
    directories: list[Path] = []
    ready = False
    try:
        for relative, content in files.items():
            path = root / relative
            if relative in originals:
                rewrite(path, originals[relative], content)
                changed.append(relative)
                continue
            make_parents(path, directories)
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                created.append(path)
                stream.write(content)
        ready = True
        yield
    except BaseException:
        for relative in reversed(changed):
            rewrite(root / relative, files[relative], originals[relative])
        for path in reversed(created):
            if (
                not path.is_symlink()
                and path.is_file()
                and (not ready or path.read_bytes() == files[path.relative_to(root)].encode())
            ):
                path.unlink()
        for folder in reversed(directories):
            if not folder.exists():
                continue
            entries = folder.iterdir()
            if next(entries, None) is None:
                folder.rmdir()
        raise


def make_parents(path: Path, directories: list[Path]) -> None:
    """Track only directories created by this write so rollback leaves others intact."""
    missing: list[Path] = []
    for folder in path.parents:
        if folder.exists():
            break
        missing.append(folder)
    for folder in reversed(missing):
        folder.mkdir()
        directories.append(folder)
