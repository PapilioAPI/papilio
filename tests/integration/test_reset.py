from pathlib import Path

import pytest
from typer.testing import CliRunner

from papilio.cli import main
from papilio.project._create import create_project
from papilio.project._layout import Layout
from papilio.project._reset import plan_reset, reset_platform


@pytest.mark.parametrize("layout", list(Layout))
def test_reset_previews_then_backs_up_selected_file(tmp_path: Path, layout: Layout) -> None:
    root = create_project("shop", tmp_path / "shop", layout)
    platform = root / "src/shop/bootstrap"
    web = platform / "api.py"
    providers = platform / "providers.py"
    original = web.read_bytes()
    web.write_text("custom web content")
    providers.write_text("custom provider content")
    adapter = platform.parent / "platform/custom.py"
    adapter.write_text("custom integration content")
    config = root / "config.yml"
    config.write_text("custom config content")
    command = ["reset", "platform", "--path", str(root), "--file", "bootstrap/api.py"]
    cli = CliRunner()

    preview = cli.invoke(main, command, terminal_width=160)
    assert preview.exit_code == 0, preview.output
    assert "Preview" in preview.output and "bootstrap/api.py" in preview.output
    assert web.read_text() == "custom web content"
    assert not (root / ".papilio").exists()

    applied = cli.invoke(main, [*command, "--apply"], terminal_width=160)
    assert applied.exit_code == 0, applied.output
    assert web.read_bytes() == original
    (backup,) = (root / ".papilio/backups").iterdir()
    assert (backup / "src/shop/bootstrap/api.py").read_text() == "custom web content"
    assert providers.read_text() == "custom provider content"
    assert adapter.read_text() == "custom integration content"
    assert config.read_text() == "custom config content"


def test_full_reset_restores_missing_file_and_keeps_custom_integration(tmp_path: Path) -> None:
    root = create_project("shop", tmp_path / "shop")
    platform = root / "src/shop/bootstrap"
    (platform / "api.py").unlink()
    custom = platform.parent / "platform/redis.py"
    custom.write_text("custom producer binding")
    result = CliRunner().invoke(main, ["reset", "platform", "--apply", "--path", str(root)])

    assert result.exit_code == 0, result.output
    assert (platform / "api.py").is_file()
    (backup,) = (root / ".papilio/backups").iterdir()
    assert "src/shop/bootstrap/api.py" in (backup / "manifest.json").read_text()
    assert custom.read_text() == "custom producer binding"


def test_reset_failure_restores_files_and_keeps_recovery_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = create_project("shop", tmp_path / "shop")
    base = root / "src/shop/bootstrap"
    first, missing, last = base / "api.py", base / "cli.py", base / "config.py"
    first.write_text("custom api")
    missing.unlink()
    last.write_text("custom config")
    changes = plan_reset(root, [path.relative_to(base.parent) for path in (first, missing, last)])
    replace = Path.replace

    def fail_last(path: Path, target: Path) -> Path:
        if target == last:
            raise OSError("replacement failed")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_last)
    with pytest.raises(OSError, match="replacement failed"):
        reset_platform(root, changes)

    assert first.read_text() == "custom api"
    assert not missing.exists()
    assert last.read_text() == "custom config"
    (backup,) = (root / ".papilio/backups").iterdir()
    assert (backup / first.relative_to(root)).read_text() == "custom api"
    assert (backup / last.relative_to(root)).read_text() == "custom config"


def test_reset_rejects_linked_bootstrap_directory(tmp_path: Path) -> None:
    root = create_project("shop", tmp_path / "shop")
    base = root / "src/shop/bootstrap"
    external = base.rename(tmp_path / "external")
    base.symlink_to(external, target_is_directory=True)
    with pytest.raises(ValueError, match="regular project path"):
        plan_reset(root, [Path("bootstrap/api.py")])
    assert not (root / ".papilio").exists()
