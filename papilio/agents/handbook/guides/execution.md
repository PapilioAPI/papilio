# Execution paths

Read the selected app's providers and the relevant platform configuration.
Trace runtime startup from app.py into boot. Keep discovery and reflection at
startup. Keep service dependencies explicit. Validate external input at its
boundary and preserve domain invariants in the owning operation.

For HTTP changes exercise the real route, permission checks, response and
error handling. For tasks and streams distinguish publication, scheduling,
delivery and acknowledgement. Check cancellation, retries, duplicate delivery
and resource cleanup with the configured broker. Never start a live worker
or send a message merely to inspect a project.

For repeated work, prepare conversions once and use bounded streams. Prefer
native async I/O and avoid copying entire files into memory.
