import json
from os import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from papilio.cli import main
from papilio.project._reset import plan_reset, reset_platform


@pytest.fixture
def root(project: Path) -> Path:
    result = CliRunner().invoke(main, ["add", "api", "fastapi", "--path", str(project)])
    assert result.exit_code == 0, result.output
    return project


def test_reset_previews_then_backs_up_selected_file(root: Path) -> None:
    platform = root / "shop/boot"
    web = platform / "api.py"
    providers = platform / "container.py"
    original = web.read_bytes()
    web.write_text("custom web content")
    providers.write_text("custom provider content")
    adapter = platform.parent / "platform/custom.py"
    adapter.write_text("custom integration content")
    config = root / "config.yml"
    config.write_text("custom config content")
    command = ["reset", "platform", "--path", str(root), "--file", "boot/api.py"]
    cli = CliRunner()

    preview = cli.invoke(main, command, terminal_width=160)
    assert preview.exit_code == 0, preview.output
    assert "Preview" in preview.output and "boot/api.py" in preview.output
    assert web.read_text() == "custom web content"
    assert not (root / ".papilio/backups").exists()

    applied = cli.invoke(main, [*command, "--apply"], terminal_width=160)
    assert applied.exit_code == 0, applied.output
    assert web.read_bytes() == original
    (backup,) = (root / ".papilio/backups").iterdir()
    assert (backup / "shop/boot/api.py").read_text() == "custom web content"
    assert providers.read_text() == "custom provider content"
    assert adapter.read_text() == "custom integration content"
    assert config.read_text() == "custom config content"


def test_full_reset_restores_missing_file_and_keeps_custom_integration(root: Path) -> None:
    platform = root / "shop/boot"
    (platform / "api.py").unlink()
    custom = platform.parent / "platform/redis.py"
    custom.write_text("custom producer binding")
    result = CliRunner().invoke(main, ["reset", "platform", "--apply", "--path", str(root)])

    assert result.exit_code == 0, result.output
    assert (platform / "api.py").is_file()
    (backup,) = (root / ".papilio/backups").iterdir()
    assert "shop/boot/api.py" in (backup / "manifest.json").read_text()
    assert custom.read_text() == "custom producer binding"


def test_reset_failure_restores_files_and_keeps_recovery_copy(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = root / "shop/boot"
    first, missing, last = base / "api.py", base / "cli.py", base / "config.py"
    first.write_text("custom api")
    missing.unlink()
    last.write_text("custom config")
    changes = plan_reset(root, [path.relative_to(base.parent) for path in (first, missing, last)])

    def fail_last(path: Path, target: Path) -> None:
        if target == last:
            raise OSError("replacement failed")
        return replace(path, target)

    monkeypatch.setattr("papilio._internal._files.replace", fail_last)
    with pytest.raises(OSError, match="replacement failed"):
        reset_platform(root, changes)

    assert first.read_text() == "custom api"
    assert not missing.exists()
    assert last.read_text() == "custom config"
    (backup,) = (root / ".papilio/backups").iterdir()
    assert (backup / first.relative_to(root)).read_text() == "custom api"
    assert (backup / last.relative_to(root)).read_text() == "custom config"


def test_reset_rejects_linked_boot_directory(root: Path, tmp_path: Path) -> None:
    base = root / "shop/boot"
    external = base.rename(tmp_path / "external")
    base.symlink_to(external, target_is_directory=True)
    with pytest.raises(ValueError, match="Unsafe directory"):
        plan_reset(root, [Path("boot/api.py")])
    assert not (root / ".papilio/backups").exists()


def test_reset_uses_recorded_content_even_after_template_upgrade(root: Path) -> None:
    from hashlib import sha256

    history = root / ".papilio/templates.json"
    document = json.loads(history.read_bytes())
    original = b"# recorded revision\r\n"
    entry = document["files"]["shop/boot/api.py"]
    entry.update(base=original.decode(), sha256=sha256(original).hexdigest())
    history.write_text(json.dumps(document))
    path = root / "shop/boot/api.py"
    path.write_bytes(b"# custom\r\n")
    changes = plan_reset(root, [Path("boot/api.py")])
    backup = reset_platform(root, changes)
    assert backup and (backup / "shop/boot/api.py").read_bytes() == b"# custom\r\n"
    assert path.read_bytes() == original
    assert reset_platform(root, plan_reset(root, [])) is None
    assert len(list((root / ".papilio/backups").iterdir())) == 1


@pytest.mark.parametrize(
    "target", ["apps/store.py", "../config.yml", "/etc/passwd", "platform/custom/provider.py"]
)
def test_reset_rejects_unmanaged_targets(root: Path, target: str) -> None:
    args = ["reset", "platform", "--file", target, "--path", str(root), "--apply"]
    assert CliRunner().invoke(main, args).exit_code == 1
    assert not (root / ".papilio/backups").exists()


def test_reset_refuses_concurrent_changes_and_linked_backups(root: Path, tmp_path: Path) -> None:
    path = root / "shop/boot/config.py"
    path.write_text("# first")
    changes = plan_reset(root, [])
    path.write_text("# second")
    with pytest.raises(ValueError, match="differs"):
        reset_platform(root, changes)
    backup = root / ".papilio/backups"
    backup.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="symbolic link"):
        reset_platform(root, plan_reset(root, []))
    assert path.read_text() == "# second"


def test_reset_rejects_tampered_history(root: Path) -> None:
    path = root / ".papilio/templates.json"
    doc = json.loads(path.read_bytes())
    doc["files"]["shop/app.py"]["base"] = "# edited"
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="Damaged"):
        plan_reset(root, [])


def test_reset_preserves_custom_provider_and_only_previews_managed_files(root: Path) -> None:
    cli = CliRunner()
    command = ["add", "platform", "sms", "--config", "--path", str(root)]
    assert cli.invoke(main, command).exit_code == 0
    custom = root / "shop/platform/sms/provider.py"
    custom.write_text("# custom")
    api = root / "shop/platform/api/provider.py"
    api.unlink()
    command = ["reset", "platform", "--path", str(root), "--json"]
    preview = cli.invoke(main, command)
    assert json.loads(preview.stdout) == {
        "files": ["shop/platform/api/provider.py"],
        "backup": None,
        "dry_run": True,
    }
    assert not api.exists()
    assert cli.invoke(main, [*command, "--apply"]).exit_code == 0
    assert api.is_file() and custom.read_text() == "# custom"
