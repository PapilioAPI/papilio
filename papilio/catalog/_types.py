from dataclasses import dataclass
from typing import Literal

Mode = Literal["bundled", "dependency", "recipe"]


@dataclass(frozen=True, slots=True)
class Capability:
    group: str
    name: str
    requirement: str
    description: str
    mode: Mode = "dependency"
    integration: str = ""


def extras(
    group: str,
    package: str,
    version: str,
    options: tuple[str, ...] | dict[str, str],
    *,
    recipes: dict[str, str] | None = None,
) -> tuple[Capability, ...]:
    if isinstance(options, tuple):
        options = dict.fromkeys(options, f"{package} extra")
    wiring = recipes or {}
    entries: list[Capability] = []
    for extra, description in options.items():
        requirement = f"{package}[{extra}]{version}"
        mode: Mode = "recipe" if extra in wiring else "dependency"
        integration = wiring.get(extra, "")
        entry = Capability(group, extra, requirement, description, mode, integration)
        entries.append(entry)
    return tuple(entries)
