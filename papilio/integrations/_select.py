"""Resolve a project selection once, before rendering or writing."""

from dataclasses import dataclass

from .._internal._names import names
from ._catalog import Recipe, catalog


@dataclass(frozen=True)
class Choice:
    recipe: Recipe
    name: str = ""
    results: str = ""

    @property
    def suffix(self) -> str:
        return f"_{self.name}" if self.name else ""

    @property
    def folder(self) -> str:
        group = self.recipe.group
        return group if group in {"storage", "bot"} else self.slot

    @property
    def slot(self) -> str:
        group = self.recipe.group
        if group == "platform":
            return self.name
        return group + self.suffix

    @property
    def component(self) -> str:
        return self.name.replace("_", "-")


def select(key: str, name: str = "", results: str = "") -> Choice:
    item = catalog().get(key)
    if item is None:
        raise ValueError(f"Unknown integration {key!r}. See papilio list.")
    if name:
        _, name = names(name)
        if name.startswith("model_"):
            raise ValueError(f"Reserved configuration name: {name}")
        if name == "default" and item.group in {"bot", "storage"}:
            raise ValueError("Omit --name to select the default instance.")
        if item.group not in {"platform", "storage", "bot", "tasks", "stream"}:
            raise ValueError(f"{item.group} has no named instances.")
    if item.group == "platform":
        reserved = {entry.group for entry in catalog().values()}
        if (
            not name
            or name.split("_")[0] in reserved
            or name in {"boot", "config", "run", "scheduler", "relay"}
        ):
            raise ValueError(f"Unavailable platform name: {name!r}")
    if results and (results != "redis" or "results" not in item.options):
        raise ValueError("Redis results are available with Taskiq and FastStream.")
    return Choice(item, name, results)


def combine(current: list[Choice], additions: list[Choice]) -> dict[str, Choice]:
    slots: dict[str, Choice] = {}
    for choice in (*current, *additions):
        existing = slots.get(choice.slot)
        if existing:
            if existing.recipe != choice.recipe:
                raise ValueError(f"{choice.slot} already uses {existing.recipe.variant}.")
            if not choice.results:
                continue
        slots[choice.slot] = choice
    if "redis" not in slots and any(
        c.results or c.recipe.options.get("redis") for c in slots.values()
    ):
        slots["redis"] = select("redis:client")
    if "api" not in slots:
        for group in ("auth", "ratelimit"):
            if group in slots:
                raise ValueError(f"Select an API before enabling {group}.")
    if "outbox" in slots:
        check_outbox(slots)
    return {key: slots[key] for key in sorted(slots)}


def check_outbox(slots: dict[str, Choice]) -> None:
    if "stream" in slots and slots["stream"].recipe.variant == "redis-pubsub":
        raise ValueError("Redis Pub/Sub has no stored-message publisher for Outbox.")
    if (
        "stream" not in slots
        or "db" not in slots
        or slots["db"].recipe.variant != "sqlalchemy:postgres"
    ):
        raise ValueError("Outbox requires a default stream and db sqlalchemy:postgres.")
