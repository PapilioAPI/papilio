from papilio.integrations.tasks._brokers import BROKERS

from ._types import Capability, extras

_TASK_DEFAULTS = {
    "taskiq": "taskiq-memory",
    "faststream": "faststream-rabbit",
    "celery": "celery-memory",
    "taskiq-redis": "taskiq-redis-list",
    "faststream-redis": "faststream-redis-list",
}


def _task_entry(name: str) -> Capability:
    key = _TASK_DEFAULTS.get(name, name)
    broker = BROKERS[key]
    extras = ",".join(broker.extras)
    return Capability(
        "tasks",
        name,
        f"papilio-tasks[{extras}]>=4.2.0,<5",
        f"Wire {broker.engine} with {broker.transport}.",
        "recipe",
        key,
    )


TASKS = (
    *extras(
        "tasks",
        "papilio-tasks",
        ">=4.2.0,<5",
        (
            "taskiq-dishka",
            "taskiq-rabbit-dishka",
            "taskiq-postgres-schedule",
            "taskiq-all",
            "faststream-results-redis",
            "faststream-cli",
            "faststream-dishka",
            "faststream-rabbit-dishka",
            "faststream-outbox-postgresql",
            "faststream-outbox-postgresql-dishka",
            "faststream-inbox-postgresql",
            "faststream-inbox-postgresql-dishka",
            "faststream-redis-dishka",
            "faststream-nats-dishka",
            "faststream-kafka-dishka",
            "faststream-confluent-dishka",
            "faststream-mqtt-dishka",
            "faststream-all",
            "celery-cli",
            "celery-gevent",
            "celery-redbeat",
            "celery-solar",
            "celery-results-sqlalchemy",
            "celery-results-s3",
            "celery-pydantic",
        ),
    ),
    Capability(
        "tasks",
        "outbox",
        "papilio-tasks[faststream-outbox-postgresql-dishka]>=4.2.0,<5",
        "Bind a PostgreSQL outbox to FastStream.",
        "recipe",
        "outbox",
    ),
    *(_task_entry(key) for key in (*_TASK_DEFAULTS, *BROKERS)),
)
