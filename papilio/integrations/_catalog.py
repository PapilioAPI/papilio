"""Read packaged choices without importing drivers or project code."""

from dataclasses import dataclass
from functools import cache
from pathlib import Path
from tomllib import loads

ROOT = Path(__file__).parent
VERSION = ">=0.1.0,<0.2"


@dataclass(frozen=True)
class Recipe:
    group: str
    variant: str
    folder: str
    requirements: tuple[str, ...]
    options: dict[str, str]

    @property
    def key(self) -> str:
        return f"{self.group}:{self.variant}"


@cache
def catalog() -> dict[str, Recipe]:
    result: dict[str, Recipe] = {}
    recipes = ROOT.rglob("recipe.toml")
    for path in sorted(recipes):
        folder = path.parent.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        data = loads(text)
        group = data["group"]
        for variant, options in data["variants"].items():
            requirements = (*data.get("requires", []), *options.pop("requires", []))
            item = Recipe(group, variant, folder, requirements, options)
            if item.key in result:
                raise ValueError(f"Duplicate integration {item.key}")
            result[item.key] = item
    return result


@cache
def packages() -> dict[str, list[str]]:
    path = ROOT / "packages.toml"
    text = path.read_text(encoding="utf-8")
    return loads(text)


def package_requirement(name: str, extras: list[str]) -> str:
    available = packages()
    if name not in available:
        raise ValueError(f"Unknown Papilio package: {name}")
    unknown = set(extras).difference(available[name])
    if unknown:
        invalid = sorted(unknown)
        raise ValueError(f"Unsupported extras for {name}: {', '.join(invalid)}")
    unique = sorted({*extras})
    selected = ",".join(unique)
    suffix = f"[{selected}]" if selected else ""
    return f"{name}{suffix}{VERSION}"
