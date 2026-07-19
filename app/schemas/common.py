from typing import Annotated

from bson import ObjectId
from pydantic import BeforeValidator


def _coerce_objectid(value: object) -> str:
    """Accept a ``str`` or ``ObjectId`` and return its canonical ``str`` form.

    Raises ``ValueError`` for anything that is not a valid ObjectId so that
    Pydantic surfaces a clear validation error at the API boundary.
    """
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, str) and ObjectId.is_valid(value):
        return value
    raise ValueError(f"Invalid ObjectId: {value!r}")


PyObjectId = Annotated[str, BeforeValidator(_coerce_objectid)]
"""Field type for MongoDB ``_id`` values exposed at the API boundary.

Models accept either a ``str`` or a ``bson.ObjectId`` and always stringify it
so the JSON response never leaks the raw ``ObjectId`` type. Conversion back to
``ObjectId`` for queries happens at the data-access layer, never in a schema.
"""