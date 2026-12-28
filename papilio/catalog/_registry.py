from dataclasses import replace

from papilio.integrations.tasks._brokers import ENGINES

from ._data import DATA
from ._files import FILES
from ._tasks import TASKS
from ._tools import TOOLS
from ._types import Capability
from ._web import WEB

CATALOG = (*TOOLS, *WEB, *DATA, *FILES, *TASKS)
INTEGRATIONS: dict[str, Capability] = {}
for _entry in CATALOG:
    if _entry.integration:
        INTEGRATIONS.setdefault(_entry.integration, _entry)
INTEGRATIONS.update({entry.name: entry for entry in TASKS if entry.name in ENGINES})


# Short CLI groups point to the same entries as the package names.
SHORTCUTS = {
    "stream": {
        entry.name.removeprefix("faststream-"): entry
        for entry in TASKS
        if entry.integration.startswith("faststream-") and entry.name != "faststream"
    },
    "bot": {"aiogram": INTEGRATIONS["aiogram"]},
    "es": {"elasticsearch": INTEGRATIONS["elasticsearch"]},
}
SHORTCUTS["stream"]["outbox"] = INTEGRATIONS["outbox"]


def capabilities(group: str | None = None) -> tuple[Capability, ...]:
    if group is None:
        return CATALOG
    if group == "integration" or group in SHORTCUTS:
        choices = INTEGRATIONS if group == "integration" else SHORTCUTS[group]
        return tuple(replace(entry, group=group, name=key) for key, entry in choices.items())
    entries = tuple(entry for entry in CATALOG if group == entry.group)
    if not entries:
        raise ValueError(f"Unknown capability group {group!r}. Run 'papilio list'.")
    return entries
