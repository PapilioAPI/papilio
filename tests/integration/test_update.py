import json
from hashlib import sha256
from pathlib import Path

from typer.testing import CliRunner

from papilio.cli import main
from papilio.project._history import HISTORY


def test_template_review_and_adoption(project: Path) -> None:
    runner = CliRunner()
    args = ["update", "--templates", "--path", str(project), "--json"]
    result = runner.invoke(main, args)
    assert result.exit_code == 0, result.output
    assert not json.loads(result.stdout)["pending"]
    record = project / HISTORY
    record.unlink()
    assert runner.invoke(main, [*args, "--apply"]).exit_code == 1
    assert not record.exists()
    assert runner.invoke(main, [*args, "--adopt", "--check"]).exit_code == 1
    assert not record.exists()
    result = runner.invoke(main, [*args, "--adopt", "--apply"])
    assert result.exit_code == 0, result.output
    assert record.is_file()


def test_template_apply_preserves_user_code_and_deleted_files(project: Path) -> None:
    runner = CliRunner()
    args = ["update", "--templates", "--path", str(project), "--json"]
    path = project / "shop/app.py"
    original = path.read_text()
    record = project / HISTORY
    previous = json.loads(record.read_text())
    base = original.replace("import main", "import old_main as main")
    previous["files"]["shop/app.py"].update(base=base, sha256=sha256(base.encode()).hexdigest())
    record.write_text(json.dumps(previous))
    path.write_text(base + "# locally edited\n")
    preview = runner.invoke(main, [*args, "--diff"])
    assert preview.exit_code == 0, preview.output
    assert "old_main" in json.loads(preview.stdout)["diff"]
    assert "old_main" in path.read_text()
    result = runner.invoke(main, [*args, "--apply"])
    assert result.exit_code == 0, result.output
    assert path.read_text() == original + "# locally edited\n"
    assert not json.loads(runner.invoke(main, args).stdout)["pending"]
    path.unlink()
    assert runner.invoke(main, [*args, "--apply"]).exit_code == 1
    assert not path.exists()


def test_custom_platform_and_live_secrets_are_excluded(project: Path) -> None:
    runner = CliRunner()
    args = ["--path", str(project)]
    (project / "config.yml").write_text("secret: do-not-record\n")
    assert runner.invoke(main, ["add", "platform", "email", *args]).exit_code == 0
    assert runner.invoke(main, ["add", "redis", *args]).exit_code == 0
    text = (project / HISTORY).read_text()
    assert "platform/email/" not in text and "do-not-record" not in text
    assert "platform/redis/" in text
    (project / "shop/platform/email/provider.py").write_text("# mine")
    result = runner.invoke(main, ["update", "--templates", "--apply", "--json", *args])
    assert result.exit_code == 0, result.output
    assert not json.loads(result.stdout)["pending"]
    assert (project / "shop/platform/email/provider.py").read_text() == "# mine"


def test_unsupported_update_returns_json(project: Path) -> None:
    result = CliRunner().invoke(main, ["update", "--json", "--path", str(project)])
    assert result.exit_code == 1
    assert ".venv" in json.loads(result.stdout)["error"]
