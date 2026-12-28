from pathlib import Path

from .._templates import task_template
from ._brokers import Broker


def has_legacy_worker(base: Path, engine: str) -> bool:
    """Keep existing projects on their original Procfile targets."""
    worker = base / "bootstrap" / "cli" / f"{engine}_worker.py"
    target = base / "bootstrap" / f"{engine}.py"
    return worker.is_file() and not target.exists()


def process_source(broker: Broker) -> str:
    template = task_template(f"{broker.engine}-app")
    if broker.engine == "faststream":
        imports = "from faststream import FastStream"
        setup = "    app.use_dishka(*bindings)"
        if broker.results:
            imports = (
                "from dishka import make_async_container\n"
                "from faststream import FastStream\n"
                "from papilio_tasks.faststream.dependencies.dishka import setup_dishka\n"
                "from papilio_tasks.faststream.results import ResultMiddleware\n"
                "from papilio_tasks.faststream.results.redis import RedisResultBackend"
            )
            component = f', component="{broker.instance}"' if broker.name else ""
            setup = task_template("faststream-result-setup").substitute(component=component) + "\n"
        return template.substitute(instance=broker.instance, imports=imports, setup=setup) + "\n"
    return (
        template.substitute(
            instance=broker.instance,
            redis=", settings.redis" if broker.results else "",
            required=" or settings.redis is None" if broker.results else "",
            enabled=" and redis" if broker.results else "",
        )
        + "\n"
    )


def processes(package: str, broker: Broker) -> dict[str, str]:
    engine = broker.engine
    target = f"{package}.bootstrap.{broker.instance}"
    process = broker.instance.replace("_", "-")
    if engine == "taskiq":
        return {
            process.replace(
                "tasks", "worker", 1
            ): f"papilio-tasks broker run {target}:create_broker",
            process.replace(
                "tasks", "scheduler", 1
            ): f"papilio-tasks scheduler beat {target}:create_scheduler",
        }
    if engine == "celery":
        return {
            engine: f"papilio-celery worker run {target}:app",
            "celery-beat": f"papilio-celery scheduler beat {target}:app",
        }
    return {process: f"papilio-faststream worker run {target}:create_app --factory"}


def test_source(package: str, broker: Broker) -> str:
    if broker.key == "taskiq-memory":
        return (
            task_template("test-memory").substitute(package=package, instance=broker.instance)
            + "\n"
        )
    if broker.key == "celery-memory":
        return task_template("test-celery").substitute(package=package) + "\n"
    if broker.engine == "celery":
        return (
            task_template("test-celery-broker").substitute(package=package, url=broker.url) + "\n"
        )
    if broker.key in {"taskiq-nats", "taskiq-nats-jetstream"}:
        return (
            task_template(f"test-{broker.key}").substitute(
                package=package, url=broker.url, instance=broker.instance
            )
            + "\n"
        )
    arguments = "" if broker.url is None else f'url=SecretStr("{broker.url}")'
    source = task_template("test").substitute(
        package=package,
        engine=broker.instance,
        config=broker.config,
        arguments=arguments,
    )
    if arguments:
        source = "from pydantic import SecretStr\n\n" + source
    return source.rstrip() + "\n"


def runtime_source() -> str:
    return task_template("celery-runtime").substitute() + "\n"
