"""Business logic layer.

Services orchestrate repository calls and enforce authorization rules (e.g.
a user may only modify expenses within households they belong to). Services
do not perform raw MongoDB queries — they delegate to :mod:`app.repositories`.
"""