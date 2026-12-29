"""Combine distribution requirements and keep the project's explicit pins."""

from collections.abc import Collection

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name

from ._catalog import VERSION
from ._select import Choice


def requirements(choices: Collection[Choice]) -> list[str]:
    needed: list[str] = []
    variants = {choice.recipe.group: choice.recipe.variant for choice in choices}
    if "ratelimit" in variants:
        extra = "rate-limit-redis" if variants["ratelimit"] == "redis" else "rate-limit"
        needed.append(f"papilio-{variants['api']}[{extra}]{VERSION}")
    for choice in choices:
        for dependency in choice.recipe.requirements:
            if dependency.startswith("papilio-") and not Requirement(dependency).specifier:
                dependency += VERSION
            needed.append(dependency)
        if choice.results:
            needed.append(choice.recipe.options["results"] + VERSION)
    return needed


def merge(existing: list[str], requested: list[str]) -> list[str]:
    output = existing.copy()
    index: dict[str, list[int]] = {}
    for position, declaration in enumerate(existing):
        name = canonicalize_name(Requirement(declaration).name)
        index.setdefault(name, []).append(position)
    for value in requested:
        incoming = Requirement(value)
        key = canonicalize_name(incoming.name)
        positions = index.get(key)
        if not positions:
            index[key] = [len(output)]
            output.append(value)
            continue
        if any(Requirement(output[pos]) == incoming for pos in positions):
            continue
        position = positions[0]
        current = Requirement(output[position])
        if len(positions) > 1 or current.marker != incoming.marker or current.url != incoming.url:
            raise ValueError(f"Review the conditional or direct requirement for {key}.")
        combined = current.specifier & incoming.specifier
        if combined.is_unsatisfiable():
            raise ValueError(f"Conflicting requirement: {current} and {incoming}")
        # A compatible exact pin already satisfies any broader incoming range.
        pinned = any(
            spec.operator == "==" and "*" not in spec.version for spec in current.specifier
        )
        if incoming.extras <= current.extras and (pinned or combined == current.specifier):
            continue
        current.extras.update(incoming.extras)
        if not pinned:
            current.specifier = combined
        output[position] = str(current)
    return output


def python_target(target: str, dependencies: list[str]) -> str:
    """The native SQL distributions use Python 3.13 syntax."""
    if not any(
        Requirement(value).name
        in {"papilio-sql", "papilio-sqlalchemy", "papilio-tortoise", "papilio-oxyde"}
        for value in dependencies
    ):
        return target
    supported = SpecifierSet(target)
    minimum = SpecifierSet(">=3.13")
    if (supported & minimum).is_unsatisfiable():
        raise ValueError("Selected SQL packages require Python 3.13 or newer.")
    if target == ">=3.11":
        return str(minimum)
    return target if set(minimum) <= set(supported) else str(supported & minimum)
