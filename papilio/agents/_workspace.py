"""Copy scoped inputs once and review text changes against the original fingerprints."""

import os
from collections.abc import Generator
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path

from .._internal._files import Files, apply

TEXT = {".py", ".pyi", ".md", ".rst", ".txt", ".jinja", ".html", ".json", ".toml"}
OMIT = {"__pycache__", "node_modules", "dist", "build", "venv"}


def selected(root: Path, context: list[str]) -> Generator[Path, None, None]:
    for value in context:
        relative = Path(value)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Invalid input path.")
        path = root
        for part in relative.parts:
            path /= part
            if path.is_symlink():
                raise ValueError(f"Refusing a linked input: {value}")
        if path.is_file():
            yield relative
        elif path.is_dir():
            yield from source_files(root, path)


def source_files(root: Path, path: Path) -> Generator[Path, None, None]:
    for directory, folders, files in os.walk(path):
        base = Path(directory)
        folders[:] = [
            d
            for d in folders
            if d not in OMIT and not d.startswith(".") and not (base / d).is_symlink()
        ]
        for name in files:
            file = base / name
            if name.startswith(".") or file.suffix not in TEXT or file.is_symlink():
                continue
            if file.is_file():
                yield file.relative_to(root)


def snapshot(root: Path, context: list[str], destination: Path | None = None) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in selected(root, context):
        content = (root / path).read_bytes()
        hashes[path.as_posix()] = sha256(content).hexdigest()
        if destination:
            copy = destination / path
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(content)
    return hashes


def regular_files(work: Path) -> Generator[Path, None, None]:
    if work.is_symlink() or not work.is_dir():
        raise ValueError("Missing or linked workspace.")
    for directory, folders, files in os.walk(work):
        base = Path(directory)
        for folder in folders:
            if (base / folder).is_symlink():
                raise ValueError(f"Linked directory in workspace: {folder}")
        for name in files:
            source = base / name
            path = source.relative_to(work)
            if source.is_symlink() or not source.is_file() or source.stat().st_nlink != 1:
                raise ValueError(f"Unsafe workspace file: {path}")
            yield path


def changes(work: Path, baseline: dict[str, str], scope: list[str]) -> Files:
    """Fail closed on unexpected writes, including new links and removed tests."""
    edits: Files = {}
    seen: set[str] = set()
    for path in regular_files(work):
        source = work / path
        key = path.as_posix()
        seen.add(key)
        if "__pycache__" in path.parts and path.suffix == ".pyc":
            continue
        if not key.isprintable():
            raise ValueError("Unprintable filename in workspace.")
        content = source.read_bytes()
        if baseline.get(key) == sha256(content).hexdigest():
            continue
        if path.suffix not in TEXT or not any(path.is_relative_to(d) for d in scope):
            raise ValueError(f"Outside the approved scope: {path}")
        if any(part.startswith(".") for part in path.parts) or b"\0" in content:
            raise ValueError(f"Refusing hidden or binary changes: {path}")
        text = content.decode()
        if path.suffix in {".py", ".pyi"}:
            compile(text, key, "exec", dont_inherit=True)
        edits[path] = text
    missing = baseline.keys() - seen
    if missing:
        removed = sorted(missing)
        raise ValueError("File removal needs manual review: " + ", ".join(removed))
    return edits


def review(root: Path, edits: Files, baseline: dict[str, str], write: bool) -> str:
    originals: Files = {}
    output: list[str] = []
    items = edits.items()
    for path, content in sorted(items):
        key = path.as_posix()
        if key in baseline:
            before = (root / path).read_bytes()
            if sha256(before).hexdigest() != baseline[key]:
                raise ValueError(f"Concurrent edit: {path}")
            originals[path] = before.decode()
        old = originals.get(path, "").splitlines(keepends=True)
        new = content.splitlines(keepends=True)
        label = f"a/{key}" if key in baseline else "/dev/null"
        lines = unified_diff(old, new, label, f"b/{key}")
        for line in lines:
            output.append(
                line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
            )
        if not old and not new:
            output.append(f"Create empty file {key}\n")
    if write:
        apply(root, edits, originals=originals, dry_run=False)
    return "".join(output)
