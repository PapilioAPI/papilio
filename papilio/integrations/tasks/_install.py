from pathlib import Path

from .._processes import add_processes
from .._templates import add_file, read_file, template
from ._adapter import adapter as render_adapter
from ._adapter import config_source
from ._brokers import Broker, broker_for
from ._runtime import (
    has_legacy_worker,
    process_source,
    processes,
    runtime_source,
    test_source,
)


def worker_files(
    changes: dict[Path, str], base: Path, broker: Broker, *, installed: bool
) -> tuple[str, str]:
    name = broker.instance
    package = base.name
    if name == "celery":
        runtime = base / "bootstrap" / "celery_runtime.py"
        adapter = base / "platform" / "celery" / "runtime.py"
        source = template("tasks/runtime").substitute()
        add_file(changes, adapter, source, installed=installed)
        content = runtime_source()
        add_file(changes, runtime, content, installed=installed)
    legacy = installed and has_legacy_worker(base, name)
    if broker.worker and not legacy:
        target = base / "bootstrap" / f"{name}.py"
        content = process_source(broker)
        add_file(changes, target, content, installed=installed)
        commands = processes(package, broker)
        add_processes(changes, base, commands, installed=installed)
    return render_adapter(broker), test_source(package, broker)


def enable_results(changes: dict[Path, str], base: Path, old: str, new: str) -> None:
    """Upgrade only untouched generated modules, leaving custom code intact."""
    before = broker_for(old)
    after = broker_for(new)
    assert before and after
    platform = base / "platform"
    adapter = platform / before.instance / "providers.py"
    if (
        adapter.is_symlink()
        or not adapter.is_file()
        or read_file(adapter) != render_adapter(before)
    ):
        raise ValueError(f"Cannot enable results on a missing or edited integration: {adapter}")
    config = adapter.with_name("config.py")
    if config.is_symlink() or not config.is_file() or read_file(config) != config_source(before):
        raise ValueError(f"Cannot enable results on a missing or edited config: {config}")
    changes[config] = config_source(after)
    changes[adapter] = render_adapter(after)
    if before.worker:
        target = base / "bootstrap" / f"{before.instance}.py"
        expected = process_source(before)
        updated = process_source(after)
        if before.instance == "stream" and (platform / "stream/outbox.py").exists():
            relay = template("stream/relay").substitute()
            expected = expected.rstrip() + "\n" + relay
            updated = updated.rstrip() + "\n" + relay
        if target.is_symlink() or not target.is_file() or read_file(target) != expected:
            raise ValueError(f"Cannot enable results on a missing or edited worker: {target}")
        changes[target] = updated
