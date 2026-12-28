from pathlib import Path

import pytest
from typer.testing import CliRunner

from papilio.cli import main


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    result = CliRunner().invoke(main, ["new", "shop", "--path", str(root)])
    assert result.exit_code == 0, result.output
    return root
