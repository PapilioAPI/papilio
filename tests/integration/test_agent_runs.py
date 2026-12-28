"""Public CLI and real child processes speaking recorded client event shapes."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from papilio.cli import main

CLI = CliRunner()
SESSION = "12345678-4321-4321-abcd-0123456789ab"
FEATURE = "shop/apps/billing/services/refunds.py"
CLIENT = r"""
import json, os, sys, time
from pathlib import Path

name = Path(sys.argv[0]).name
if sys.argv[1:] == ["--version"]:
    print("test 1.0")
    sys.exit()

args = sys.argv[1:]
prompt = sys.stdin.read()
assert "Allow a partial refund" in prompt
assert "Allow a partial refund" not in args
assert not Path("config.yml").exists()
assert not Path(".env").exists()
assert not Path("shop/apps/other").exists()
assert not Path(".git").exists()
assert not any("bypass" in a or "yolo" in a or a == "--last" for a in args)
session = "12345678-4321-4321-abcd-0123456789ab"
mode = os.environ.get("TEST_CLIENT", "edit")
if prompt.startswith("Continue"):
    assert session in args
    if mode == "mismatch":
        session = "88888888-4321-4321-abcd-0123456789ab"

def emit(**event):
    print(json.dumps(event), flush=True)

if name == "codex":
    assert args[0] == "exec" and "--json" in args
    emit(type="thread.started", thread_id=session)
elif name == "claude":
    assert "-p" in args and "stream-json" in args
    emit(type="system", subtype="init", session_id=session)
elif name == "gemini":
    assert "stream-json" in args and "--approval-mode" in args
    emit(type="init", session_id=session)
elif name == "copilot":
    assert "--output-format=json" in args
    assert "--allow-tool=write" not in args
    assert "--allow-tool=write(shop/apps/billing/**)" in args
    emit(type="session.start", data={"sessionId":session})
if mode == "sleep":
    Path("ready").touch()
    time.sleep(30)
if mode == "incomplete":
    sys.exit(0)
if mode == "exit":
    sys.exit(9)
path = Path("shop/apps/billing/services/refunds.py")
if mode == "edit" or mode == "invalid":
    path.write_text("invalid ?" if mode == "invalid" else "refund = 1\n")
elif mode == "escape":
    Path("pyproject.toml").write_text("replaced")
elif mode == "remove":
    Path("shop/apps/billing/__init__.py").unlink()
elif mode == "link":
    path.symlink_to(Path("pyproject.toml").absolute())
if name == "codex":
    emit(type="item.completed", item={"type":"agent_message","text":"done"})
    emit(type="turn.completed")
elif name == "claude":
    emit(type="result", session_id=session, result="done", subtype="success")
elif name == "gemini":
    emit(type="message", role="assistant", content="done")
    emit(type="result", status="success")
elif name == "copilot":
    emit(type="assistant.message", data={"content":"done"})
    emit(type="result", exitCode=0)
"""


@pytest.fixture
def shop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "shop"
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.delenv("PAPILIO_AGENTS", raising=False)
    monkeypatch.delenv("PAPILIO_STANDARDS_DIR", raising=False)
    assert CLI.invoke(main, ["new", "shop", "--path", str(root)]).exit_code == 0
    monkeypatch.chdir(root)
    for name in ("billing", "other"):
        assert CLI.invoke(main, ["add", "app", name]).exit_code == 0
    (root / ".env").write_text("PRIVATE")
    return root


@pytest.fixture
def clients(shop: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    tools = shop.parent / "bin"
    tools.mkdir()
    for name in ("codex", "claude", "gemini", "copilot"):
        script = tools / name
        script.write_text(f"#!{sys.executable}\n{CLIENT}")
        script.chmod(0o700)
    monkeypatch.setenv("PATH", str(tools))
    return tools


def call(*args: str) -> dict[str, Any]:
    result = CLI.invoke(main, ["agent", *args, "--json"])
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)


def plan(name: str = "codex") -> str:
    result = call(
        "plan",
        "feature",
        "refunds",
        "--app",
        "billing",
        "--agent",
        name,
        "--request",
        "Allow a partial refund",
    )
    assert result["status"] == "planned"
    assert not Path(result["workspace"]).exists()
    assert "config.yml" not in result["inputs"]
    assert FEATURE in result["prompt"]
    return result["id"]


@pytest.mark.parametrize("client", ["codex", "claude", "gemini", "copilot"])
def test_scoped_run_resume_review_and_apply(shop: Path, clients: Path, client: str) -> None:
    identifier = plan(client)
    result = call("run", identifier)
    assert result["status"] == "needs-review"
    assert result["session"] == SESSION
    assert result["output"] == "done"
    assert result["files"] == [FEATURE]
    assert not (shop / FEATURE).exists()
    assert call("status", identifier)["binary"] == str(clients / client)
    assert call("resume", identifier)["session"] == SESSION
    assert CLI.invoke(main, ["agent", "apply", identifier]).exit_code == 1
    assert "+refund = 1" in call("diff", identifier)["output"]
    assert call("apply", identifier)["status"] == "applied"
    assert (shop / FEATURE).read_bytes() == b"refund = 1\n"
    assert CLI.invoke(main, ["agent", "apply", identifier]).exit_code == 1


@pytest.mark.parametrize("mode", ["escape", "remove", "invalid", "link", "exit", "incomplete"])
def test_no_apply_after_client_failure(
    shop: Path, clients: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("TEST_CLIENT", mode)
    identifier = plan()
    assert CLI.invoke(main, ["agent", "run", identifier]).exit_code == 1
    assert call("status", identifier)["status"] == "failed"
    assert CLI.invoke(main, ["agent", "apply", identifier]).exit_code == 1
    assert not (shop / FEATURE).exists()
    assert (shop / "shop/apps/billing/__init__.py").is_file()
    assert "[tool.papilio]" in (shop / "pyproject.toml").read_text()


@pytest.mark.parametrize("which", ["scope", "proposal", "session", "project"])
def test_drift_blocks_apply(
    shop: Path, clients: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    identifier = plan()
    work = Path(call("run", identifier)["workspace"])
    call("diff", identifier)
    if which == "scope":
        (shop / "shop/apps/billing/changed.py").touch()
    elif which == "proposal":
        (work / FEATURE).write_text("refund = 2")
    elif which == "session":
        monkeypatch.setenv("TEST_CLIENT", "mismatch")
        assert CLI.invoke(main, ["agent", "resume", identifier]).exit_code == 1
    else:
        monkeypatch.chdir(shop.parent)
    assert CLI.invoke(main, ["agent", "apply", identifier]).exit_code == 1
    assert not (shop / FEATURE).exists()


def test_cancel_active_process(shop: Path, clients: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_CLIENT", "sleep")
    identifier = plan()
    work = Path(call("status", identifier)["workspace"])
    process = subprocess.Popen(
        [sys.executable, "-m", "papilio", "agent", "run", identifier],
        cwd=shop,
        env=os.environ.copy(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        for _ in range(200):
            if (work / "ready").exists() or process.poll() is not None:
                break
            time.sleep(0.025)
        assert (work / "ready").is_file()
        assert call("status", identifier)["status"] == "running"
        assert CLI.invoke(main, ["agent", "run", identifier]).exit_code == 1
        assert call("cancel", identifier)["status"] == "cancelling"
        assert process.wait(timeout=6) != 0
        assert call("status", identifier)["status"] == "cancelled"
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def test_prompt_only_and_disabled_client(shop: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")
    result = CLI.invoke(
        main,
        ["agent", "prompt", "review", "--app", "billing", "--file", "-"],
        input="Review only this app",
    )
    assert result.exit_code == 0 and "Review only this app" in result.stdout
    assert not (shop.parent / "cache").exists()
    for client in ("generic", "cursor", "windsurf", "codex"):
        identifier = plan(client)
        result = CLI.invoke(main, ["agent", "run", identifier])
        assert result.exit_code == 1 and "prompt" in result.stderr
        assert call("status", identifier)["status"] == "planned"


def test_skills_and_workflows(shop: Path) -> None:
    workflows = call("skills")
    assert set(workflows) == {
        "app",
        "feature",
        "integrate",
        "migrate",
        "review",
        "diagnose",
        "verify",
    }
    args = ["add", "agents", "claude", "codex", "generic", "--skills"]
    assert CLI.invoke(main, [*args, "--dry-run"]).exit_code == 0
    assert not (shop / ".agents").exists()
    assert CLI.invoke(main, args).exit_code == 0
    assert CLI.invoke(main, args).exit_code == 0
    for name in workflows:
        for folder in (".claude", ".agents"):
            skill = shop / folder / "skills" / f"papilio-{name}" / "SKILL.md"
            assert workflows[name] in skill.read_text()
    assert call("prompt", "app", "checkout")["scope"][0] == "shop/apps/checkout"
    for action in ("review", "diagnose", "verify"):
        assert call("prompt", action)["scope"] == []
    result = call("prompt", "integrate", "storage:local")
    assert "Generator preview" in result["prompt"]
    report = CLI.invoke(main, ["update", "--templates", "--json"])
    assert report.exit_code == 0
    evidence = shop / "report.json"
    evidence.write_text(report.stdout)
    assert (
        "Update evidence"
        in call("prompt", "migrate", "--report", str(evidence), "--app", "billing")["prompt"]
    )


def test_native_plan_uses_configured_client_but_never_runs_it(shop: Path, clients: Path) -> None:
    with (shop / "pyproject.toml").open("a") as out:
        out.write('\n[tool.papilio.agents]\nenabled = ["claude"]\n')
    assert call("plan", "verify")["client"] == "claude"
    assert call("doctor", "codex")["codex"]["version"] == "test 1.0"
    assert call("list")["copilot"] == ".github/copilot-instructions.md"


def test_read_only_plan_rejects_an_edit(
    shop: Path, clients: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = call(
        "plan",
        "review",
        "--app",
        "billing",
        "--agent",
        "codex",
        "--request",
        "Allow a partial refund",
    )
    assert result["scope"] == []
    attempt = CLI.invoke(main, ["agent", "run", result["id"]])
    assert attempt.exit_code == 1 and "Outside" in attempt.stderr
    assert not (shop / FEATURE).exists()


def test_stale_plan_and_cross_project_paths_are_refused(shop: Path, clients: Path) -> None:
    identifier = plan()
    (shop / "shop/apps/billing/services/changed.py").touch()
    changed = CLI.invoke(main, ["agent", "run", identifier])
    assert changed.exit_code == 1 and "inputs changed" in changed.stderr
    for args in (
        ["status", "../bad"],
        ["prompt", "app", "../escape"],
        ["plan", "feature", "edit", "--app", "missing"],
    ):
        assert CLI.invoke(main, ["agent", *args]).exit_code == 1


def test_precedence_and_no_instruction_leaks(shop: Path) -> None:
    assert CLI.invoke(main, ["add", "agents", "claude", "codex", "--skills"]).exit_code == 0
    (shop / "AGENTS.override.md").write_text("Local requirements")
    facts = call("plan", "verify", "--agent", "codex")
    assert "AGENTS.override.md" in facts["inputs"]
    assert ".agents/skills/papilio-verify/SKILL.md" in facts["inputs"]
    assert ".agents/skills/papilio-migrate/SKILL.md" not in facts["inputs"]
    assert "CLAUDE.md" not in facts["inputs"]
    assert not any(name.startswith(".claude/") for name in facts["inputs"])


def test_machine_progress_is_separate_from_final_payload(shop: Path, clients: Path) -> None:
    identifier = plan()
    result = CLI.invoke(main, ["agent", "run", identifier, "--jsonl"])
    assert result.exit_code == 0
    assert [json.loads(line)["status"] for line in result.stdout.splitlines()] == [
        "running",
        "needs-review",
    ]


def test_all_profiles_install_workflows_and_export_prompts(shop: Path) -> None:
    profiles = call("list")
    args = ["add", "agents", *profiles, "--skills"]
    result = CLI.invoke(main, args)
    assert result.exit_code == 0, result.output
    workflows = call("skills")
    for folder in (
        ".agents",
        ".claude",
        ".github",
        ".gemini",
        ".cursor",
        ".windsurf",
        ".opencode",
        ".cline",
        ".kiro",
    ):
        for name in workflows:
            path = shop / folder / "skills" / f"papilio-{name}" / "SKILL.md"
            assert workflows[name] in path.read_text()
    for client, entry in profiles.items():
        assert (shop / entry).is_file()
        exported = call("prompt", "review", "--app", "billing", "--agent", client)
        assert exported["client"] == client
        assert exported["scope"] == []
