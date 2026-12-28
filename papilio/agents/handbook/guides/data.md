# Data paths

Start at the existing repository and inspect its installed driver and session
contract. Keep transaction ownership at the use case. Test rollback and a
read from a fresh session after commit. Preserve explicit nulls and distinguish
them from omitted updates.

Use native batch reads for multiple keys. Reconstruct order, duplicate positions
and missing keys at the owning boundary. Verify all-hit, partial-hit and cold
cache paths, including connection counts. Invalidate affected keys after commit.

Check pagination against a stable unique order and identical filter scopes.
Measure round trips, plans, row counts and peak memory on representative data.
For search, graph and vector operations verify the actual installed backend's
index, query and consistency semantics before selecting an operation.
