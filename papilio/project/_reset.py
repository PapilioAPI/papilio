from collections.abc import Mapping, Sequence
from importlib.resources import files
from importlib.resources.abc import Traversable
from json import dumps
from pathlib import Path
from shutil import copy2
from string import Template
from tempfile import mkdtemp
from tomllib import loads

from papilio.integrations._bootstrap import integration_sources
from papilio.integrations._install import read_selection
from papilio.project._manifest import read_starter


def _templates(source: Traversable, prefix: Path) -> dict[Path, Traversable]:
    templates: dict[Path, Traversable] = {}
    entries = source.iterdir()
    for item in sorted(entries, key=lambda entry: entry.name):
        if item.is_dir():
            children = _templates(item, prefix / item.name)
            templates.update(children)
        elif item.name.endswith(".tmpl"):
            templates[prefix / item.name.removesuffix(".tmpl")] = item
    return templates


def plan_reset(root: Path, selected: Sequence[Path]) -> dict[Path, str]:
    starter = read_starter(root)
    platform = root / "src" / starter.package
    if not (platform / "bootstrap/discovery.py").is_file():
        raise ValueError("Compare bootstrap/discovery.py with a fresh project before resetting.")
    source = files("papilio").joinpath("_templates", "modular", "project")
    templates: dict[Path, Traversable] = {}
    for folder in ("platform", "bootstrap", "cli"):
        directory = source.joinpath(folder)
        prefix = Path(folder)
        entries = _templates(directory, prefix)
        templates.update(entries)
    unknown = [path for path in selected if path not in templates]
    if unknown:
        paths = ", ".join(str(path) for path in unknown)
        raise ValueError(f"No starter platform template for {paths}.")
    values = {
        "project": starter.name,
        "package": starter.package,
        "layout": starter.layout.value,
        "api_section": starter.layout.api_section,
        "cli_owner": starter.layout.cli_owner,
        "section_depth": "1" if starter.layout.value == "modular" else "0",
    }
    manifest = (root / "pyproject.toml").read_text(encoding="utf-8")
    config = loads(manifest)
    selected_keys = read_selection(config["tool"]["papilio"])
    api = config["tool"]["papilio"].get("api", "fastapi")
    if api == "litestar":
        templates[Path("bootstrap/api.py")] = files("papilio").joinpath(
            "_templates", "integrations", "litestar", "api.py.tmpl"
        )
    for parts in integration_sources(selected_keys, api).values():
        values.update(parts)
    changes: dict[Path, str] = {}
    for relative in dict.fromkeys(selected or tuple(templates)):
        path = platform / relative
        parent = path
        while parent != root:
            if parent.is_symlink():
                raise ValueError(f"Reset requires a regular path: {parent.relative_to(root)}.")
            parent = parent.parent
        source_text = templates[relative].read_text(encoding="utf-8")
        expected = Template(source_text).substitute(values)
        if not path.exists() or path.read_bytes() != expected.encode():
            changes[path] = expected
    return changes


def reset_platform(root: Path, changes: Mapping[Path, str]) -> Path:
    backups = root / ".papilio" / "backups"
    if backups.is_symlink() or backups.parent.is_symlink():
        raise ValueError("The backup directory must be a regular project path.")
    backups.mkdir(parents=True, exist_ok=True)
    directory = mkdtemp(prefix="platform-", dir=backups)
    backup = Path(directory)

    replaced: dict[Path, Path] = {}
    created: list[str] = []
    for path in changes:
        relative = path.relative_to(root)
        if path.exists():
            old = backup / relative
            old.parent.mkdir(parents=True, exist_ok=True)
            copy2(path, old)
            replaced[path] = old
        else:
            filename = relative.as_posix()
            created.append(filename)
    metadata = {
        "replaced": [path.relative_to(root).as_posix() for path in replaced],
        "created": created,
    }
    note = dumps(metadata, indent=2)
    (backup / "manifest.json").write_text(note + "\n", encoding="utf-8")

    written: list[Path] = []
    try:
        for path, text in changes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            written.append(path)
            path.write_text(text, encoding="utf-8")
    except OSError:
        for path in reversed(written):
            if path in replaced:
                copy2(replaced[path], path)
            else:
                path.unlink(missing_ok=True)
        raise
    return backup
