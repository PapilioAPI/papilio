import json
import os
import sys
from pathlib import Path
from tomllib import loads

import pytest
from packaging.requirements import Requirement
from typer.testing import CliRunner

from papilio.cli import main
from papilio.install._resolve import resolve
from papilio.install._run import run


def snapshot(root: Path) -> dict[Path, bytes]:
    return {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("manager", ["uv", "poetry", "pdm", "pip"])
def test_preview_is_offline_and_uses_project_manager(
    tmp_path: Path, manager: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli = CliRunner()
    target = ["--path", str(tmp_path)]
    result = cli.invoke(main, ["new", "orders", "--manager", manager, *target])
    assert result.exit_code == 0
    before = snapshot(tmp_path)
    monkeypatch.setenv("PATH", "")
    result = cli.invoke(
        main, ["install", "httpx", "papilio-redis[dishka]", "--json", "--dry-run", *target]
    )
    assert result.exit_code == 0, result.output
    assert not result.stderr
    preview = json.loads(result.stdout)
    assert preview["manager"] == manager and preview["dry_run"]
    assert preview["files"] == ["pyproject.toml"]
    assert preview["requirements"] == ["httpx", "papilio-redis[dishka]>=0.0.1,<0.2"]
    assert snapshot(tmp_path) == before
    assert not (tmp_path / ".venv").exists()


def test_archive_install_uses_files_extra(project: Path) -> None:
    result = CliRunner().invoke(
        main, ["install", "papilio-files[archive]", "--json", "--dry-run", "--path", str(project)]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["requirements"] == ["papilio-files[archive]>=0.0.1,<0.2"]


def test_pip_creates_local_env_and_reuses_it(project: Path) -> None:
    manifest = project / "pyproject.toml"
    with manifest.open("a") as out:
        out.write('\n[project.optional-dependencies]\nnet=["httpx"]\n')
    steps = resolve(project, groups=("dev",), extras=("net",), python="python3.13").commands
    assert steps[0] == ("python3.13", "-m", "venv", ".venv")
    assert steps[1][1:7] == ("-m", "pip", "install", "--no-input", "-e", ".[net]")
    assert [Requirement(req).name for req in steps[1][7:]] == ["httpx", "pytest", "ruff", "pyright"]
    interpreter = Path(steps[1][0])
    interpreter.parent.mkdir(parents=True)
    interpreter.touch()
    (project / ".venv/pyvenv.cfg").touch()
    assert resolve(project).commands == [
        (str(interpreter), "-m", "pip", "install", "--no-input", "-e", ".")
    ]


@pytest.mark.parametrize(
    "params",
    [
        ["--config"],
        ["--group", "wrong"],
        ["--extra", "wrong"],
        ["--locked"],
        ["--locked", "--manager", "poetry"],
        ["--manager", "pdm", "--locked"],
        ["invalid requirement!"],
        ["papilio-http[unknown]"],
        ["--provider", "api"],
    ],
)
def test_invalid_requests_do_not_touch_files(project: Path, params: list[str]) -> None:
    before = snapshot(project)
    result = CliRunner().invoke(main, ["install", *params, "--path", str(project)])
    assert result.exit_code != 0 and result.stderr and not result.stdout
    assert snapshot(project) == before


@pytest.fixture
def uv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Drive a subprocess without touching a real user environment or package index.
    directory = tmp_path / "manager"
    directory.mkdir()
    executable = directory / "uv"
    executable.write_text(
        f"#!{sys.executable}\n"
        + """
from pathlib import Path
import os
import sys
assert 'VIRTUAL_ENV' not in os.environ
assert 'PYTHONPATH' not in os.environ
assert sys.argv[1:3]==['sync','--inexact']
print('Install https://alice:secret@example.net/lib?token=key')
if os.getenv('WRITE_LOCK'):
    Path('uv.lock').write_text('new lock')
sys.exit(int(os.environ.get('STATUS', '0')))
"""
    )
    executable.chmod(0o755)
    monkeypatch.setenv("PATH", str(directory) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("VIRTUAL_ENV", "/foreign")
    return executable


def test_external_package_and_custom_provider_are_independent(project: Path, uv: Path) -> None:
    cli = CliRunner()
    command = ["install", "--manager", "uv", "--path", str(project), "--json"]
    result = cli.invoke(main, [*command, "some-sdk==1.0"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["files"] == ["pyproject.toml"]
    assert "secret" not in result.output and "token=key" not in result.output
    assert "Install <url>" in result.stderr
    assert not (project / "shop/platform/sms").exists()
    provider = [*command, "some-sdk==1.0", "--provider", "sms", "--config"]
    first = cli.invoke(main, provider)
    assert first.exit_code == 0, first.output
    assert (project / "shop/platform/sms/config.py").is_file()
    assert (project / "shop/platform/sms/provider.py").is_file()
    manifest = loads((project / "pyproject.toml").read_text())
    assert manifest["project"]["dependencies"].count("some-sdk==1.0") == 1
    assert manifest["tool"]["papilio"]["manager"] == "pip"
    assert json.loads(cli.invoke(main, provider).stdout)["files"] == []


def test_credentials_are_hidden_in_preview(project: Path) -> None:
    url = "sdk @ https://alice:secret@example.net/test.whl?token=key"
    result = CliRunner().invoke(
        main, ["install", url, "--dry-run", "--json", "--path", str(project)]
    )
    assert result.exit_code == 0
    assert json.loads(result.stdout)["requirements"] == ["sdk @ <url>"]
    assert "secret" not in result.output and "token=key" not in result.output


@pytest.mark.parametrize("existing", [False, True])
def test_failed_install_restores_project_and_lock(
    project: Path, uv: Path, monkeypatch: pytest.MonkeyPatch, existing: bool
) -> None:
    monkeypatch.setenv("STATUS", "7")
    monkeypatch.setenv("WRITE_LOCK", "1")
    if existing:
        (project / "uv.lock").write_text("previous lock")
    before = snapshot(project)
    result = CliRunner().invoke(
        main,
        [
            "install",
            "httpx",
            "--provider",
            "sms",
            "--config",
            "--manager",
            "uv",
            "--path",
            str(project),
        ],
    )
    assert result.exit_code != 0 and "status 7" in result.stderr
    assert snapshot(project) == before
    assert not (project / "shop/platform/sms").exists()


def test_locked_install_protects_existing_lock(
    project: Path, uv: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("WRITE_LOCK", "1")
    lock = project / "uv.lock"
    lock.write_text("before")
    command = ["install", "--manager", "uv", "--locked", "--path", str(project)]
    cli = CliRunner()
    failed = cli.invoke(main, command)
    assert failed.exit_code == 1 and "changed" in failed.stderr
    assert lock.read_text() == "before"
    assert "Cannot change requirements" in cli.invoke(main, [*command, "httpx"]).stderr


def test_changed_project_aborts_before_execution(project: Path) -> None:
    installation = resolve(project, ("httpx",))
    path = project / "pyproject.toml"
    path.write_text(path.read_text() + "\n# local edit\n")
    with pytest.raises(ValueError, match="changed"):
        run(installation, output=print)
    assert not (project / ".venv").exists()
    assert "local edit" in path.read_text()


def test_mismatched_manager_or_linked_lock_is_rejected(project: Path) -> None:
    lock = project / "uv.lock"
    lock.symlink_to(project / "config.yml")
    with pytest.raises(ValueError, match="uv.lock"):
        resolve(project)
    cli = CliRunner()
    result = cli.invoke(main, ["install", "--manager", "uv", "--path", str(project)])
    assert result.exit_code == 1 and "regular uv.lock" in result.stderr


def test_pip_group_includes_resolve_without_disclosing_urls(project: Path) -> None:
    path = project / "pyproject.toml"
    groups = """
core = ['httpx; python_version >= "3.11"']
sdk = [{include-group = "core"}, "sdk @ https://alice:private@example.net/test.whl"]
cycle = [{include-group = "cycle"}]
"""
    path.write_text(path.read_text().replace("[dependency-groups]", "[dependency-groups]" + groups))
    cli = CliRunner()
    command = ["install", "--dry-run", "--json", "--path", str(project), "--group"]
    result = cli.invoke(main, [*command, "sdk"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["commands"][-1][-2:] == [
        'httpx; python_version >= "3.11"',
        "sdk @ <url>",
    ]
    assert "alice:private" not in result.output
    error = cli.invoke(main, [*command, "cycle"])
    assert error.exit_code == 1 and "Invalid dependency groups" in error.stderr
