"""Data-access layer.

Repository functions live here — one module per collection. They own all raw
MongoDB queries (``database.collection(...)``), take the
``AsyncIOMotorDatabase`` as an argument (injected from the route handler via
:func:`app.api.deps.get_database`) and return plain Python dicts/values or
:mod:`app.schemas` objects.

Never call MongoDB directly from a router or a service.
"""