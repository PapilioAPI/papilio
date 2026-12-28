import ast
from collections.abc import Sequence
from pathlib import Path
from tomllib import loads

from ._bootstrap import (
    integration_sources,
)
from ._templates import read_file


def _imports(source: str) -> set[tuple[int, str | None, str, str | None]]:
    return {
        (node.level, node.module, item.name, item.asname)
        for node in ast.parse(source).body
        if isinstance(node, ast.ImportFrom)
        for item in node.names
    }


def _update_block(filename: str, source: str, before: str, after: str, key: str) -> str:
    if source.count(before) == 1:
        return source.replace(before, after, 1)
    if before.startswith("from "):
        # Ruff may merge imports or sort application-owned imports among ours.
        present = _imports(source)
        if _imports(before) <= present:
            added = [line for line in after.splitlines() if not _imports(line) <= present]
            if not added:
                return source
            anchor = before.partition(" import ")[0] + " import "
            if anchor in source:
                return source.replace(anchor, "\n".join(added) + "\n" + anchor, 1)
    raise ValueError(f"Missing or edited {key} in bootstrap/{filename}.")


def api_backend(base: Path) -> str:
    source = (base.parent.parent / "pyproject.toml").read_text()
    manifest = loads(source)
    return manifest["tool"]["papilio"].get("api", "fastapi")


def bootstrap_files(base: Path, current: Sequence[str], selected: Sequence[str]) -> dict[Path, str]:
    changes: dict[Path, str] = {}
    api = api_backend(base)
    updated = integration_sources(selected, api)
    for filename, parts in integration_sources(current, api).items():
        target = base / "bootstrap" / filename
        if not target.is_file() or target.is_symlink():
            raise ValueError(f"Missing bootstrap/{filename}.")
        original = read_file(target)
        source = original
        for key, block in parts.items():
            source = _update_block(filename, source, block, updated[filename][key], key)
        if source != original:
            changes[target] = source
    return changes
