Add one feature to a selected Papilio app and test its public behavior.

Trace one comparable feature from its entrypoint through its public contract.
Preview `papilio add feature NAME --app APP --dry-run`. Reuse selected sections
and avoid replacing existing modules. Derive tests from the requested examples,
including one failure path and one unchanged caller. Stop if the feature needs
a new dependency, schema or cross-app write outside the approved scope.
