from datetime import datetime, timezone

from bson import ObjectId

from app.repositories.base import serialize_doc, serialize_value


def test_serialize_doc_none_returns_none():
    assert serialize_doc(None) is None


def test_serialize_doc_renames_id():
    oid = ObjectId()
    doc = {"_id": oid, "name": "x"}

    out = serialize_doc(doc)

    assert out == {"id": str(oid), "name": "x"}
    assert "_id" not in out


def test_serialize_doc_converts_objectid_in_arbitrary_fields():
    oid = ObjectId()
    doc = {"_id": ObjectId(), "home_id": oid}

    out = serialize_doc(doc)

    assert out["home_id"] == str(oid)


def test_serialize_doc_converts_datetime_to_iso():
    ts = datetime(2026, 7, 18, 12, 0, tzinfo=timezone.utc)
    doc = {"_id": ObjectId(), "created_at": ts}

    out = serialize_doc(doc)

    assert out["created_at"] == ts.isoformat()


def test_serialize_doc_handles_array_of_objectids():
    h1, h2 = ObjectId(), ObjectId()
    doc = {"_id": ObjectId(), "homes": [h1, h2]}

    out = serialize_doc(doc)

    assert out["homes"] == [str(h1), str(h2)]
    assert all(isinstance(h, str) for h in out["homes"])


def test_serialize_doc_handles_array_of_subdocs():
    u1, u2 = ObjectId(), ObjectId()
    doc = {
        "_id": ObjectId(),
        "divided_by": [
            {"user_id": u1, "total": 22.65},
            {"user_id": u2, "total": 22.65},
        ],
    }

    out = serialize_doc(doc)

    assert out["divided_by"] == [
        {"user_id": str(u1), "total": 22.65},
        {"user_id": str(u2), "total": 22.65},
    ]


def test_serialize_doc_keeps_scalars_untouched():
    doc = {"_id": ObjectId(), "name": "Ana", "total": 45.30, "ok": True}

    out = serialize_doc(doc)

    assert out == {
        "id": doc["_id"].__str__(),
        "name": "Ana",
        "total": 45.30,
        "ok": True,
    }


def test_serialize_value_passes_through_unknown_types():
    assert serialize_value(42) == 42
    assert serialize_value("hi") == "hi"


def test_serialize_value_serializes_objectid_and_datetime():
    oid = ObjectId()
    ts = datetime(2026, 7, 18, 12, 0, tzinfo=timezone.utc)

    assert serialize_value(oid) == str(oid)
    assert serialize_value(ts) == ts.isoformat()