# Project architecture

## Startup

```mermaid
flowchart TD
    entry["app.py"] --> cli["boot/cli.py"]
    cli --> proc["boot/Procfile"]
    cli --> discovery["boot/discovery.py"]
    factories["boot/api.py · stream.py · tasks.py"] --> discovery
    factories --> config["boot/config.py"]
    factories --> container["boot/container.py"]
    container --> discovery
    container --> provider["platform/*/provider.py"]
    config --> settings["platform/*/config.py"]
    discovery -.-> apps["apps/*"]
    provider --> settings
    apps --> platform["platform/*"]
    apps --> libs["Papilio packages"]
    provider --> libs
```

## App boundaries

```mermaid
flowchart LR
    api["billing/api"] --> contracts["billing/contracts"]
    cli["billing/cli"] --> contracts
    services["billing/services"] --> contracts
    services --> domain["billing/domain"]
    db["billing/postgres"] --> domain
    contracts --> domain
    bindings["billing/providers.py"] --> services
    bindings --> db
```

## SQLAlchemy sessions

Request `AsyncSession` through Dishka. Within that request, `tx.atomic()` uses
the same session. Resolving the session leaves the connection in the pool until
the first database operation. Start an explicit transaction before its first
query. A previous query may already have started an implicit transaction.

The default is manual commit. To commit a pending implicit transaction when
the request completes successfully, configure the generated project in
`config.yml` with `papilio-sqlalchemy>=0.0.2`.

```yaml
db:
  session:
    autocommit: true
```

Explicit commits and rollbacks take effect immediately. An error escaping
the scope discards pending work. An open explicit transaction or savepoint
still requires its owner's decision. Connection isolation is unchanged.

Pool settings such as `db.pool_size` are optional. Extra engine options such as
`connect_args` go under `db.options`. The previous `db.options.session_options`
is accepted when `db.session` is absent. The Outbox relay only uses engine settings.

## Caching outside HTTP

Selecting cache support binds the application backend during CLI commands,
Taskiq execution, FastStream consumption and aiogram polling. Each Taskiq delivery
has its own request scope, including when the broker is in memory.

The Redis integration stores bytes by default. Set `cache.objects: true` in
the generated configuration to cache Python objects in the separate object
namespace. This uses pickle. Only enable it when all writers are trusted.
