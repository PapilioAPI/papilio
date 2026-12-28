"""One authored workflow for installed skills and standalone prompts."""

from pathlib import Path

from .._internal._files import Files
from ._profiles import PROFILES

SKILLS = ("app", "feature", "integrate", "migrate", "review", "diagnose", "verify")
READ_ONLY = {"review", "diagnose", "verify"}


def workflow(name: str) -> str:
    if name not in SKILLS:
        raise ValueError(f"Unknown workflow {name!r}. Run papilio agent skills.")
    source = Path(__file__).with_name("skills") / f"{name}.md"
    return source.read_text(encoding="utf-8")


def skill_files(agents: list[str]) -> Files:
    files: Files = {}
    locations = {PROFILES[name].skills for name in agents}
    for action in SKILLS:
        text = workflow(action)
        description, body = text.split("\n\n", 1)
        name = f"papilio-{action}"
        header = f"---\nname: {name}\ndescription: {description}\n"
        for location in locations:
            directory = Path(location) / name
            front = header
            if action not in READ_ONLY:
                if location == ".claude/skills":
                    front += "disable-model-invocation: true\n"
                if location == ".agents/skills" and "codex" in agents:
                    files[directory / "agents/openai.yaml"] = (
                        "policy:\n  allow_implicit_invocation: false\n"
                    )
            files[directory / "SKILL.md"] = f"{front}---\n\n{body}"
    return files
