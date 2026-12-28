---
paths:
  - "**/domain/**/*.py"
  - "**/models/**/*.py"
  - "**/postgres/**/*.py"
  - "**/repositories/**/*.py"
  - "**/redis.py"
  - "**/cache.py"
  - "**/graph.py"
  - "**/vector.py"
  - "migrations/**/*.py"
---
Read `docs/engineering/papilio/python-web/data.md` and
`docs/engineering/papilio/guides/data.md` from the project root.
Keep queries in the owning feature and check transaction lifetime before
adding cache invalidation or publishing an event.
