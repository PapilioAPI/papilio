import re
from collections.abc import Mapping, Sequence
from typing import cast

from ._defaults import DEFAULTS, EXTENSIONS, integration_name
from .tasks._brokers import broker_for


def read_selection(settings: Mapping[str, object]) -> list[str]:
    value = settings.get("integrations")
    if not isinstance(value, list):
        raise ValueError(
            "This starter predates optional integrations. Compare platform, bootstrap "
            "and [tool.papilio] with a fresh project before adding integrations."
        )
    keys = cast(list[object], value)
    return merge_selection([], keys)


def merge_selection(current: Sequence[str], additions: Sequence[object]) -> list[str]:
    selected: dict[str, str] = {}
    for key in (*current, *additions):
        if (
            not isinstance(key, str)
            or key not in DEFAULTS
            and key not in EXTENSIONS
            and not re.fullmatch(r"platform-[a-z][a-z0-9_]*", key)
            and not broker_for(key)
        ):
            raise ValueError(f"Unknown integration: {key!r}.")
        name = integration_name(key)
        existing = selected.setdefault(name, key)
        if existing == key:
            continue
        if existing.replace("+redis", "") == key.replace("+redis", ""):
            if "+redis" in key:
                selected[name] = key
        else:
            raise ValueError(
                f"Choose one {name} broker per name. Use --name for a separate worker."
            )
    keys = selected.values()
    return sorted(keys)
