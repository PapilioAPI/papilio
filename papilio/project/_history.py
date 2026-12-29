"""Keep pristine runtime templates separate from edits in the working tree."""

import json
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from typing import Any

from .._internal._files import Files

HISTORY = Path(".papilio/templates.json")


def managed(files: Files, options: Any) -> Files:
    package = Path(options["package"])
    custom = {
        slot
        for slot, entry in options.get("integrations", {}).items()
        if entry["key"].startswith("platform:")
    }
    selected: Files = {}
    for path, content in files.items():
        if path.name == "__init__.py":
            continue
        if path == package / "app.py" or path.parent == package / "boot":
            selected[path] = content
        elif path.parent.parent == package / "platform" and path.parent.name not in custom:
            selected[path] = content
    return selected


def history(text: str) -> dict[str, Any]:
    data = json.loads(text)
    try:
        if data["schema"] != 1:
            raise ValueError("Unsupported template history format.")
        for path, item in data["files"].items():
            content = item["base"].encode()
            if sha256(content).hexdigest() != item["sha256"]:
                raise ValueError(f"Damaged template history for {path}.")
    except (AttributeError, TypeError, KeyError) as exc:
        raise ValueError("Invalid template history.") from exc
    return data["files"]


def snapshot(files: Files, options: Any, previous: str = "") -> str:
    entries = history(previous) if previous else {}
    revision = version("papilio-eco")
    inputs = {
        "package": options["package"],
        "discovery": options.get("discovery", {}),
        "integrations": options.get("integrations", {}),
    }
    for path, content in managed(files, options).items():
        data = content.encode()
        entries[path.as_posix()] = {
            "revision": revision,
            "inputs": inputs,
            "sha256": sha256(data).hexdigest(),
            "base": content,
        }
    return json.dumps({"schema": 1, "files": entries}, indent=2, sort_keys=True) + "\n"
