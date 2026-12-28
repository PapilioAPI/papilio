"""Offline project guidance. Client execution is deliberately independent."""

from dataclasses import dataclass
from os import getenv
from pathlib import Path

from .._internal._files import Files, new_files

BUNDLE = Path(__file__).with_name("handbook")
GUIDES = Path("docs/engineering/papilio")


@dataclass(frozen=True)
class Profile:
    entry: str = "AGENTS.md"
    skills: str = ".agents/skills"
    binary: str = ""


PROFILES = {
    "codex": Profile(binary="codex"),
    "claude": Profile("CLAUDE.md", ".claude/skills", "claude"),
    "gemini": Profile("GEMINI.md", ".gemini/skills", "gemini"),
    "copilot": Profile(".github/copilot-instructions.md", ".github/skills", "copilot"),
    "cursor": Profile(skills=".cursor/skills", binary="cursor-agent"),
    "windsurf": Profile(skills=".windsurf/skills"),
    "opencode": Profile(skills=".opencode/skills", binary="opencode"),
    "cline": Profile(skills=".cline/skills", binary="cline"),
    "kiro": Profile(skills=".kiro/skills", binary="kiro-cli"),
    "aider": Profile(binary="aider"),
    "generic": Profile(),
}


def selection(agents: list[str] | None, disabled: bool = False) -> list[str]:
    if disabled:
        if agents:
            raise ValueError("Choose either --agent or --no-agents.")
        return []
    if not agents:
        values = getenv("PAPILIO_AGENTS", "").split(",")
        agents = [name.strip() for name in values if name.strip()]
    for name in agents:
        if name not in PROFILES:
            supported = ", ".join(PROFILES)
            raise ValueError(f"Unknown agent {name!r}. Supported agents: {supported}.")
    unique = dict.fromkeys(agents)
    return list(unique)


def read(profile: Path, file: str) -> str:
    path = profile / file
    if not path.resolve().is_relative_to(profile) or not path.is_file():
        raise ValueError(f"Missing or invalid profile file: {path}")
    if not path.stat().st_mode & 0o444:
        raise PermissionError(f"Unreadable profile file: {path}")
    try:
        # Keep custom guides byte-identical across CRLF and LF checkouts.
        text = path.read_bytes().decode()
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid UTF-8 in {path} at byte {exc.start}.") from exc
    if not text.strip():
        raise ValueError(f"Blank profile file: {path}")
    return text


def guidance(agents: list[str]) -> Files:
    source = getenv("PAPILIO_STANDARDS_DIR")
    profile = BUNDLE
    placement = "apps.md"
    if source:
        checkout = Path(source)
        if not checkout.is_absolute() or not checkout.is_dir():
            raise ValueError("Set PAPILIO_STANDARDS_DIR to an existing absolute directory.")
        checkout = checkout.resolve()
        profile = (checkout / "profiles/papilio").resolve()
        if not profile.is_relative_to(checkout):
            raise ValueError("Expected profiles/papilio inside PAPILIO_STANDARDS_DIR.")
        if not (profile / placement).exists():
            placement = "layouts/modular.md"

    core = read(profile, "core.md").strip()
    layout = read(profile, placement).strip()
    entry = f"{core}\n\n{layout}\n"
    encoded = entry.encode()
    if len(encoded) >= 4096:
        raise ValueError(f"core.md and {placement} must total under 4096 UTF-8 bytes.")

    files = {Path(PROFILES[name].entry): entry for name in agents}
    if source:
        for topic in ("data", "execution", "review"):
            file = f"guides/{topic}.md"
            files[GUIDES / file] = read(profile, file)
        return files

    handbook = bundled_guides(agents)
    files.update(handbook)
    return files


def bundled_guides(agents: list[str]) -> Files:
    files: Files = {}
    paths = BUNDLE.rglob("*")
    for path in sorted(paths):
        if not path.is_file() or path.name in {"apps.md", "core.md"}:
            continue
        relative = path.relative_to(BUNDLE)
        if relative.parts[0] == "claude":
            if "claude" in agents:
                files[Path(".claude/rules") / path.name] = path.read_text(encoding="utf-8")
        elif path.suffix == ".md" or path.name == "LICENSE":
            files[GUIDES / relative] = path.read_text(encoding="utf-8")
    return files


def preview(root: Path, files: Files, agents: list[str]) -> dict[Path, str]:
    """Collect all conflicts before committing any part of an install."""
    actions: dict[Path, str] = {}
    for path, content in files.items():
        try:
            edits = new_files(root, {path: content}, {})
        except ValueError:
            actions[path] = "Conflict"
        else:
            actions[path] = "Create" if edits else "Skip (identical)"
    override = Path("AGENTS.override.md")
    if "codex" in agents and ((root / override).exists() or (root / override).is_symlink()):
        actions[override] = "Conflict"
    return actions
