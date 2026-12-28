from pathlib import Path

import pytest
from packaging.requirements import Requirement

from papilio.install._resolve import dependency
from papilio.install.managers import Manager, commands
from papilio.integrations._requirements import merge


@pytest.mark.parametrize(
    ("manager", "expected"),
    [
        (Manager.uv, ("uv", "sync", "--inexact", "--locked", "--group", "dev", "--extra", "net")),
        (Manager.pdm, ("pdm", "install", "--check", "--dev", "--group", "dev", "--group", "net")),
        (
            Manager.poetry,
            ("poetry", "install", "--no-interaction", "--with", "dev", "--extras", "net"),
        ),
    ],
)
def test_native_locked_install(tmp_path: Path, manager: Manager, expected: tuple[str, ...]) -> None:
    actual = commands(tmp_path, manager, locked=True, groups=("dev",), extras=("net",), python=None)
    assert actual == [expected]


def test_catalog_is_used_only_for_known_packages() -> None:
    assert dependency("Papilio_Cli[dishka]") == "papilio-cli[dishka]>=0.1.0,<0.2"
    assert dependency("papilio-cli==0.1.0") == "papilio-cli==0.1.0"
    assert dependency("some-sdk[api]") == "some-sdk[api]"
    with pytest.raises(ValueError, match="Unsupported extras"):
        dependency("papilio-cli[wrong]")


@pytest.mark.parametrize(
    "value",
    [
        "httpx[http2]>=0.22; python_version >= '3.12'",
        "tools @ file:///tmp/tool.whl",
        "httpx==0.28.1",
    ],
)
def test_repeat_preserves_the_original_declaration(value: str) -> None:
    assert merge([value], [value]) == [value]


def test_compatible_explicit_constraint_is_respected() -> None:
    result = merge(["demo>=1"], ["demo[fast]<3"])
    assert Requirement(result[0]) == Requirement("demo[fast]>=1,<3")
    assert merge(result, ["demo[fast]<3"]) == result
    with pytest.raises(ValueError, match="Review"):
        merge(["demo>=1"], ["demo @ file:///new.whl"])
    with pytest.raises(ValueError, match="Review"):
        merge(["demo>=1"], ["demo; python_version >= '3.13'"])
