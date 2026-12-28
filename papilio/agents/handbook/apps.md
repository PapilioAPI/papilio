## App placement

Each domain owns its code under `<package>/apps/<app>/`. Group related features
inside the selected sections. Use the existing contracts for cross-app calls.
Preview additions with `papilio add app billing --dry-run` and
`papilio add feature refunds --app billing --dry-run`.

In a runtime project the app's bindings live in `providers.py`, integrations in
`<package>/platform/`, startup and discovery in `<package>/boot/`, and the CLI
entrypoint in `<package>/app.py`. A library can omit the entire runtime.
