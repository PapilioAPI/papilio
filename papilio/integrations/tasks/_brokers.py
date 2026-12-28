"""Generate native Papilio Tasks apps and explicit worker entrypoints."""

import re
from dataclasses import dataclass, replace

RESULT_TTL = 3600
ENGINES = {"taskiq": "Taskiq", "faststream": "FastStream", "celery": "Celery"}
REDIS = "redis://127.0.0.1:6379/0"
RABBIT = "amqp://guest:guest@127.0.0.1:5672/"
KAFKA = "127.0.0.1:9092"
NATS = "nats://127.0.0.1:4222"


@dataclass(frozen=True)
class Broker:
    engine: str
    transport: str
    prefix: str
    url: str | None = None
    name: str = ""
    results: bool = False

    @property
    def instance(self) -> str:
        role = {"taskiq": "tasks", "faststream": "stream"}.get(self.engine, self.engine)
        return f"{role}_{self.name}" if self.name else role

    @property
    def router(self) -> str:
        return f"{self.name}_router" if self.name else "router"

    @property
    def key(self) -> str:
        return f"{self.engine}-{self.transport}"

    @property
    def config(self) -> str:
        return f"{ENGINES[self.engine]}Config"

    @property
    def module(self) -> str:
        default = self.transport.replace("-", "_")
        name = {"aio-sqs": "sqs", "nats-jetstream": "nats"}.get(self.transport, default)
        return f"papilio_tasks.{self.engine}.brokers.{name}"

    @property
    def extras(self) -> tuple[str, ...]:
        extras = self.transport_extras
        if self.results:
            storage = "taskiq-redis" if self.engine == "taskiq" else "faststream-results-redis"
            if storage not in extras:
                return (*extras, storage)
        return extras

    @property
    def transport_extras(self) -> tuple[str, ...]:
        if self.key == "taskiq-memory":
            return ("taskiq",)
        if self.key == "taskiq-rabbit":
            return ("taskiq-rabbit-dishka",)
        if self.engine == "celery":
            return (self.key, "celery-cli") if self.worker else (self.key,)
        key = f"{self.engine}-redis" if self.transport.startswith("redis-") else self.key
        if self.transport == "nats-jetstream":
            key = "taskiq-nats"
        if self.engine == "faststream":
            return (f"{key}-dishka", "faststream-cli", "faststream-dishka")
        return (key, "taskiq-dishka")

    @property
    def worker(self) -> bool:
        return self.transport != "memory"

    @property
    def defaults(self) -> dict[str, object]:
        values: dict[str, object] = {} if self.url is None else {"url": self.url}
        if self.engine == "celery" and self.worker:
            values.update(broker_pool_limit=10, broker_pool_acquire_timeout=None)
        if self.engine == "taskiq" and self.transport not in {"memory", "zmq"}:
            queue = self.instance if self.name else "jobs"
            values["queue"] = queue
            if self.transport == "nats-jetstream":
                values["stream_name"] = queue
                values["stream_config"] = {"retention": "workqueue"}
                values["consumer_config"] = {}
            if self.transport == "rabbit":
                values["exchange"] = "jobs"
            if self.transport == "postgresql":
                values["table"] = "papilio_jobs"
            if self.transport == "ydb":
                values["database"] = "/local"
            if self.transport in {"sqs", "aio-sqs"}:
                values["region"] = "us-east-1"
        if self.engine in {"taskiq", "faststream"}:
            values["broker_options"] = {}
        return values

    def settings(self, package: str) -> dict[str, object]:
        """Scope result keys to the project and worker sharing the Redis server."""
        values = self.defaults
        if self.results:
            values["results"] = {
                "backend": "redis",
                "ttl": RESULT_TTL,
                "namespace": f"{package}:{self.instance}",
            }
        return values


BROKERS = {
    broker.key: broker
    for broker in (
        Broker("taskiq", "memory", "InMemory"),
        Broker("taskiq", "rabbit", "Rabbit", RABBIT),
        Broker("taskiq", "kafka", "Kafka", KAFKA),
        Broker("taskiq", "nats", "Nats", NATS),
        Broker("taskiq", "nats-jetstream", "Nats", NATS),
        Broker("taskiq", "zmq", "ZeroMQ", "tcp://127.0.0.1:5555"),
        Broker("taskiq", "postgresql", "PostgreSQL", "postgresql://localhost/jobs"),
        Broker("taskiq", "service-bus", "ServiceBus", ""),
        Broker("taskiq", "sqs", "SQS"),
        Broker("taskiq", "aio-sqs", "SQS"),
        Broker("taskiq", "ydb", "Ydb", "grpc://localhost:2136"),
        Broker("faststream", "rabbit", "Rabbit", RABBIT),
        Broker("faststream", "kafka", "Kafka", KAFKA),
        Broker("faststream", "confluent", "Kafka", KAFKA),
        Broker("faststream", "nats", "Nats", NATS),
        Broker("faststream", "mqtt", "MQTT", "mqtt://localhost:1883"),
        Broker("taskiq", "redis-list", "RedisList", REDIS),
        Broker("taskiq", "redis-pubsub", "RedisPubSub", REDIS),
        Broker("taskiq", "redis-stream", "RedisStream", REDIS),
        Broker("faststream", "redis-list", "RedisList", REDIS),
        Broker("faststream", "redis-pubsub", "RedisPubSub", REDIS),
        Broker("faststream", "redis-stream", "RedisStream", REDIS),
        Broker("celery", "memory", "InMemory"),
        Broker("celery", "rabbit", "Rabbit", RABBIT),
        Broker("celery", "redis-list", "RedisList", REDIS),
        Broker("celery", "sqs", "SQS", "sqs://"),
        Broker("celery", "pgmq", "PGMQ", "pgmq://localhost/jobs"),
        Broker("celery", "confluent", "Confluent", "confluentkafka://localhost:9092"),
        Broker("celery", "gcpubsub", "PubSub", "gcpubsub://projects/example"),
        Broker("celery", "zookeeper", "ZooKeeper", "zookeeper://localhost:2181"),
        Broker("celery", "azure-storage-queues", "AzureStorageQueues", ""),
    )
}


def broker_for(key: str) -> Broker | None:
    base, separator, name = key.partition(":")
    key = base.removesuffix("+redis")
    broker = BROKERS.get(key)
    if base.endswith("+redis"):
        if broker is None or broker.engine not in {"taskiq", "faststream"}:
            raise ValueError("Use --results redis with Taskiq or FastStream.")
        broker = replace(broker, results=True)
    if not separator:
        return broker
    if broker is None or broker.engine not in {"taskiq", "faststream"}:
        raise ValueError("Use --name with a Taskiq or FastStream broker.")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name == "beat":
        raise ValueError("Use a lowercase broker name such as reports. 'beat' is reserved.")
    return replace(broker, name=name)
