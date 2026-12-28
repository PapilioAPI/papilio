import json

from .._templates import task_template
from ._brokers import RESULT_TTL, Broker


def _construct(broker: Broker) -> str:
    if broker.key == "celery-memory":
        return "    app = transport.InMemoryApp()\n    app.conf.task_always_eager = True"
    if broker.engine == "celery":
        return task_template("celery-broker").substitute(prefix=broker.prefix)
    create, attach = "return ", ""
    if broker.results and broker.engine == "taskiq":
        create = "instance = "
        attach = (
            "\n        if redis is not None:\n"
            "            backend = result_backend(options.results, redis)\n"
            "            instance.with_result_backend(backend)\n"
            "        return instance"
        )
    if broker.key == "taskiq-memory":
        if broker.results:
            return (
                "    def factory() -> transport.InMemoryBroker:\n"
                f"        instance = transport.InMemoryBroker(**options.broker_options){attach}\n\n"
                "    app = transport.InMemoryApp(broker_factory=factory)"
            )
        return (
            "    factory = partial(transport.InMemoryBroker, **options.broker_options)\n"
            "    app = transport.InMemoryApp(broker_factory=factory)"
        )
    if broker.engine == "faststream":
        return "    app = create_transport(options)"
    if broker.transport.startswith("redis-"):
        native = {
            "redis-list": "ListQueueBroker",
            "redis-pubsub": "PubSubBroker",
            "redis-stream": "RedisStreamBroker",
        }[broker.transport]
        defaults = ""
        if broker.transport == "redis-stream":
            defaults = '        kwargs.setdefault("consumer_id", "0")\n'
        return task_template("taskiq-redis").substitute(
            prefix=broker.prefix, native=native, defaults=defaults, create=create, attach=attach
        )
    return task_template(broker.key).substitute(create=create, attach=attach)


def _config_fields(broker: Broker, imports: list[str]) -> list[str]:
    if broker.engine == "celery" and broker.worker:
        imports.append("from pydantic import BaseModel, NonNegativeInt, PositiveFloat, SecretStr")
        return [
            "    url: SecretStr",
            "    broker_pool_limit: NonNegativeInt = 10",
            "    broker_pool_acquire_timeout: PositiveFloat | None = None",
        ]
    secret = ", SecretStr" if broker.url is not None else ""
    field = ", Field" if broker.engine != "celery" else ""
    imports.append(f"from pydantic import BaseModel{field}{secret}")
    fields: list[str] = []
    for key, value in broker.defaults.items():
        if key == "url":
            fields.append("    url: SecretStr")
        elif isinstance(value, dict):
            default = f"default={json.dumps(value)}" if value else "default_factory=dict"
            fields.append(f"    {key}: dict[str, Any] = Field({default}, repr=False)")
        else:
            fields.append(f'    {key}: str = "{value}"')
    return fields


def _faststream_factory(broker: Broker, imports: list[str]) -> str:
    module = "redis" if broker.transport.startswith("redis-") else broker.transport
    native = "RedisBroker" if module == "redis" else f"{broker.prefix}Broker"
    symbols = "Channel, RabbitBroker" if module == "rabbit" else native
    imports.append(f"from faststream.{module} import {symbols}")
    # Preserve the delivery settings of the Papilio Tasks factories.
    defaults = {
        "KafkaBroker": '    kwargs.setdefault("acks", "all")\n',
        "RabbitBroker": (
            "    channel = Channel(publisher_confirms=True, on_return_raises=True)\n"
            '    kwargs.setdefault("default_channel", channel)\n'
        ),
    }
    settings = defaults.get(native, "")
    source = task_template("faststream").substitute(
        prefix=broker.prefix, native=native, defaults=settings
    )
    return source + "\n\n\n"


def _async_imports(broker: Broker) -> str:
    stdlib = "from collections.abc import AsyncGenerator\n"
    if broker.results and broker.engine == "faststream":
        stdlib += "from datetime import timedelta\n"
    if broker.transport == "memory" or broker.engine == "faststream" or broker.results:
        stdlib += "from functools import partial\n"
    if broker.results and broker.engine == "faststream" and broker.name:
        stdlib += "from typing import Annotated\n"
    return stdlib


def _signatures(broker: Broker, task_results: bool) -> tuple[str, str]:
    arguments = f"options: {broker.config}, modules: tuple[str, ...]"
    if task_results:
        arguments += ", redis: RedisConfig | None = None"
    if task_results or broker.key == "taskiq-nats-jetstream":
        arguments = f"\n    {arguments}\n"
    parameters = f"options: {broker.config}"
    if broker.engine != "faststream":
        parameters += ", modules: tuple[str, ...]"
    if task_results:
        parameters += ", redis: RedisConfig | None"
    if len(parameters) + len("def provider() -> Provider:") > 100:
        parameters = f"\n    {parameters}\n"
    return arguments, parameters


def _result_reader(broker: Broker, imports: list[str]) -> str:
    if not broker.results:
        return ""
    if broker.engine == "taskiq":
        imports.extend(
            [
                "from papilio_tasks.taskiq.results.reader import ResultReader, open_results",
                "from papilio_tasks.taskiq.results.redis import RedisAsyncResultBackend",
                "from taskiq.serializers import JSONSerializer",
            ]
        )
        reader = task_template("taskiq-reader").substitute(instance=broker.instance)
    else:
        imports.extend(
            [
                "from papilio_redis import Client",
                "from papilio_tasks.faststream.results import ResultReader",
                "from papilio_tasks.faststream.results.redis import RedisResultBackend",
            ]
        )
        client = "Client[bytes]"
        if broker.name:
            # Named streams share the Redis client in the default Dishka component.
            imports.append("from dishka import FromComponent")
            client = 'Annotated[Client[bytes], FromComponent("")]'
        reader = task_template("faststream-results").substitute(client=client)
    return "\n" + reader + "\n"


def _producer(broker: Broker, imports: list[str]) -> str:
    if broker.engine == "celery":
        return task_template("celery").substitute(prefix=broker.prefix)
    if broker.engine == "faststream":
        # Publishing must not register the worker's subscriptions.
        source = "app = create_transport(options)"
    elif broker.results:
        source = "app = build(options, modules, redis)"
    else:
        source = "app = build(options, modules)"
    runner = broker.transport == "memory"
    readers = _result_reader(broker, imports)
    return task_template("producer").substitute(
        readers=readers,
        source=source,
        component=f', component="{broker.instance}"' if broker.name else "",
        producer="InMemoryRunner" if runner else f"{broker.prefix}Producer",
        method="run" if runner else "producer",
    )


def adapter(broker: Broker) -> str:
    imports = [f"import {broker.module} as transport", "from dishka import Provider, Scope"]
    task_results = broker.results and broker.engine == "taskiq"
    factory = ""
    if broker.engine == "faststream":
        factory = _faststream_factory(broker, imports)
    elif task_results:
        factory = task_template("taskiq-results").substitute() + "\n\n\n"
    if broker.key in {"taskiq-sqs", "taskiq-aio-sqs"}:
        kind = "capo" if broker.transport == "sqs" else "aio"
        imports.append(f"from {broker.module}.{kind} import SQSBroker, SQSQueue")
    stdlib = (
        "from collections.abc import Generator\n"
        if broker.engine == "celery"
        else _async_imports(broker)
    )
    construct = _construct(broker)
    provider = _producer(broker, imports)
    generic = {
        "taskiq-nats": "[transport.NatsBroker]",
        "taskiq-nats-jetstream": "[transport.PullBasedJetStreamBroker]",
    }.get(broker.key, "")
    imports.append("from papilio_tools.discovery import get, load_modules")
    arguments, parameters = _signatures(broker, task_results)
    transport, *dependencies = imports
    dependencies.sort()
    headers = "\n".join([transport, *dependencies])
    return (
        task_template("app")
        .substitute(
            stdlib=stdlib,
            imports=headers,
            prefix=broker.prefix,
            config=broker.config,
            extra="from .config import ResultConfig\n" if task_results else "",
            factory=factory,
            generic=generic,
            arguments=arguments,
            local_imports="from ..redis.config import RedisConfig\n" if task_results else "",
            runtime="\nfrom .runtime import TaskRuntime" if broker.engine == "celery" else "",
            parameters=parameters,
            construct=construct,
            router=broker.router,
            provider=provider,
        )
        .lstrip()
        + "\n"
    )


def config_source(broker: Broker) -> str:
    config_imports: list[str] = []
    fields = _config_fields(broker, config_imports)
    if broker.results:
        fields.append("    results: ResultConfig = Field(default_factory=ResultConfig)")
    result = ""
    if broker.results:
        result = (
            task_template("result-config").substitute(instance=broker.instance, ttl=RESULT_TTL)
            + "\n\n\n"
        )
    types = (
        "from typing import Any, Literal\n\n" if broker.results else "from typing import Any\n\n"
    )
    headers = "\n".join(config_imports)
    config = task_template("config").substitute(
        types=types if broker.engine != "celery" else "",
        imports=headers,
        config=broker.config,
        fields="\n".join(fields) or "    pass",
        result_config=result,
    )
    return config + "\n"
