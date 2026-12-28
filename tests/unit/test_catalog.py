import pytest
from packaging.requirements import Requirement

from papilio.integrations._catalog import catalog, package_requirement, packages
from papilio.integrations._requirements import merge, python_target, requirements
from papilio.integrations._select import combine, select


def test_catalog_covers_transports_independently() -> None:
    families = {key.partition(":")[0] for key in catalog()}
    assert {"api", "db", "storage", "bot", "tasks", "stream", "outbox", "platform"} <= families
    assert {
        key.removeprefix("tasks:taskiq:") for key in catalog() if key.startswith("tasks:taskiq:")
    } == {
        "memory",
        "rabbit",
        "kafka",
        "nats",
        "nats-jetstream",
        "zmq",
        "postgresql",
        "service-bus",
        "sqs",
        "aio-sqs",
        "ydb",
        "redis-list",
        "redis-pubsub",
        "redis-stream",
    }
    assert {
        key.removeprefix("tasks:celery:") for key in catalog() if key.startswith("tasks:celery:")
    } == {
        "memory",
        "rabbit",
        "redis-list",
        "sqs",
        "pgmq",
        "confluent",
        "gcpubsub",
        "zookeeper",
        "azure-storage-queues",
    }
    assert {key.removeprefix("stream:") for key in catalog() if key.startswith("stream:")} == {
        "rabbit",
        "kafka",
        "confluent",
        "nats",
        "mqtt",
        "redis-list",
        "redis-pubsub",
        "redis-stream",
    }


def test_recipes_reference_known_extras() -> None:
    for key, recipe in catalog().items():
        choices = [
            select(
                key,
                "custom" if recipe.group == "platform" else "",
                "redis" if "results" in recipe.options else "",
            )
        ]
        if recipe.group == "ratelimit":
            choices.append(select("api:litestar"))
        for dependency in requirements(choices):
            req = Requirement(dependency)
            if req.name.startswith("papilio-"):
                assert req.extras <= set(packages()[req.name]), (key, req)


def test_merge_unions_extras_without_replacing_pin() -> None:
    pinned = "papilio-fastapi[dishka]==0.1.0"
    requested = package_requirement("papilio-fastapi", ["search", "search"])
    merged = merge([pinned], [requested, requested])
    assert merged == ["papilio-fastapi[dishka,search]==0.1.0"]
    with pytest.raises(ValueError, match="Unsupported extras"):
        package_requirement("papilio-fastapi", ["fake"])


@pytest.mark.parametrize(
    "spec",
    ["<0.1.0", "==0.2.0", ">=1", "; python_version < '3.12'", " @ https://example.com/archive.whl"],
)
def test_conflicting_requirements_need_review(spec: str) -> None:
    with pytest.raises(ValueError):
        merge(["papilio-cli" + spec], [package_requirement("papilio-cli", [])])


def test_python_target_tracks_native_sql_requirements() -> None:
    assert python_target(">=3.11", ["papilio-storage"]) == ">=3.11"
    assert python_target(">=3.11", ["papilio-sql"]) == ">=3.13"
    with pytest.raises(ValueError, match="3.13"):
        python_target(">=3.11,<3.13", ["papilio-sqlalchemy"])


def test_independent_results_share_one_redis_client() -> None:
    choices = combine(
        [],
        [
            select("tasks:taskiq:nats", results="redis"),
            select("stream:kafka", results="redis"),
            select("cache:layered"),
        ],
    )
    assert set(choices) == {"tasks", "stream", "redis", "cache"}
