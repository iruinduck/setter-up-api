from datetime import datetime
from typing import Any

from bson import ObjectId


def serialize_doc(doc: dict[str, Any] | None) -> dict[str, Any]:
    """Return a JSON-safe copy of a MongoDB document.

    Converts ``_id``/``ObjectId`` fields to ``str`` and ``datetime`` fields to
    ISO 8601 strings so the result can be returned directly through a Pydantic
    response model. Returns ``None`` unchanged to simplify repository usage.
    """
    if doc is None:
        return None

    out: dict[str, Any] = {}
    for key, value in doc.items():
        # Rename Mongo's `_id` to the REST-friendly `id` so response models can
        # declare a plain `id` field without per-route alias tweaking.
        out_key = "id" if key == "_id" else key
        if isinstance(value, ObjectId):
            out[out_key] = str(value)
        elif isinstance(value, datetime):
            out[out_key] = value.isoformat()
        elif isinstance(value, list):
            out[out_key] = [
                serialize_doc(v) if isinstance(v, dict) else serialize_value(v)
                for v in value
            ]
        elif isinstance(value, dict):
            out[out_key] = serialize_doc(value)
        else:
            out[out_key] = value
    return out


def serialize_value(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value