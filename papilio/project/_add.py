from collections.abc import Sequence
from pathlib import Path

import tomlkit

from papilio.catalog._types import Capability
from papilio.integrations._install import integration_files
from papilio.integrations._selection import merge_selection, read_selection
from papilio.project._layout import Layout

from ._config import config_files
from ._manifest import add_dependencies, project_settings


def plan_add(root: Path, entries: Sequence[Capability]) -> dict[Path, str]:
    manifest = root / "pyproject.toml"
    original = manifest.read_text(encoding="utf-8")
    document = tomlkit.parse(original)
    changes: dict[Path, str] = {}
    add_dependencies(document, entries)
    additions = [entry.integration for entry in entries if entry.integration]
    if additions:
        package, settings = project_settings(document)
        current = read_selection(settings)
        selected = merge_selection(current, additions)
        layout = settings.get("layout")
        if not isinstance(layout, str) or layout not in tuple(Layout):
            raise ValueError("tool.papilio.layout must be modular, layered or mvc.")
        files = integration_files(root, package, current, selected, additions)
        changes.update(files)
        settings_files = config_files(root, package, entries)
        changes.update(settings_files)
        if selected != current:
            document["tool"]["papilio"]["integrations"] = selected
    rendered = tomlkit.dumps(document)
    if rendered != original:
        changes[manifest] = rendered
    return changes
