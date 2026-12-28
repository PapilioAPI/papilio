from collections.abc import MutableMapping, Sequence
from io import StringIO
from pathlib import Path
from typing import Protocol, cast

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.error import YAMLError

from papilio.catalog._types import Capability
from papilio.integrations._defaults import config_defaults


class _Yaml(Protocol):
    preserve_quotes: bool

    def indent(self, *, mapping: int, sequence: int, offset: int) -> None: ...
    def load(self, stream: str) -> object: ...
    def dump(self, data: object, stream: StringIO) -> None: ...


def read_yaml(text: str) -> tuple[_Yaml, MutableMapping[str, object]]:
    parser = YAML()
    yaml = cast(_Yaml, parser)
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)
    try:
        raw = yaml.load(text)
    except YAMLError as exc:
        raise ValueError("Invalid YAML in the project configuration.") from exc
    if raw is None:
        return yaml, CommentedMap()
    if not isinstance(raw, CommentedMap):
        raise ValueError("Expected a mapping in the project configuration.")
    return yaml, cast(MutableMapping[str, object], raw)


def config_files(root: Path, package: str, entries: Sequence[Capability]) -> dict[Path, str]:
    defaults = config_defaults(package, entries)
    changes: dict[Path, str] = {}
    example = root / "config.example.yml"
    original = example.read_text(encoding="utf-8") if example.exists() else ""
    for path in (example, root / "config.yml"):
        text = original
        if path != example and path.exists():
            text = path.read_text(encoding="utf-8")
        yaml, data = read_yaml(text)
        missing = {key: value for key, value in defaults.items() if key not in data}
        changed = bool(missing)
        data.update(missing)
        for name, options in defaults.items():
            if "results" not in options:
                continue
            existing = data[name]
            if isinstance(existing, CommentedMap) and "results" not in existing:
                existing["results"] = options["results"]
                changed = True
        if changed:
            stream = StringIO()
            yaml.dump(data, stream)
            changes[path] = stream.getvalue()
        elif not path.exists():
            changes[path] = text
    return changes
