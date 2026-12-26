"""Tests for idempotent MongoDB collection and index initialization."""

from __future__ import annotations

from unittest.mock import MagicMock

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import CollectionInvalid

from app.services.db_init import REQUIRED_COLLECTIONS, initialize_database


def _make_fake_database(existing_collections: list[str] | None = None) -> tuple[MagicMock, dict]:
    existing = list(existing_collections or [])
    collections: dict[str, MagicMock] = {}

    db = MagicMock()
    db.name = "safesite_ai"
    db.list_collection_names.side_effect = lambda: list(existing)

    def create_collection(name: str) -> MagicMock:
        if name in existing:
            raise CollectionInvalid(f"collection {name} already exists")
        existing.append(name)
        return collections.setdefault(name, MagicMock())

    def get_collection(name: str) -> MagicMock:
        col = collections.setdefault(name, MagicMock())
        col.create_index.side_effect = lambda keys, name, unique=False: name
        return col

    db.create_collection.side_effect = create_collection
    db.__getitem__.side_effect = get_collection
    return db, collections


def test_initialize_database_creates_all_required_collections_and_no_fake_data() -> None:
    fake_db, collections = _make_fake_database()

    result = initialize_database(fake_db)

    assert result.database == "safesite_ai"
    assert tuple(result.collections_created) == REQUIRED_COLLECTIONS
    assert result.collections_existing == []
    assert len(REQUIRED_COLLECTIONS) == 12

    for col_mock in collections.values():
        col_mock.insert_one.assert_not_called()
        col_mock.insert_many.assert_not_called()


def test_initialize_database_is_idempotent() -> None:
    fake_db, _ = _make_fake_database()

    first = initialize_database(fake_db)
    second = initialize_database(fake_db)

    assert len(first.collections_created) == 12
    assert second.collections_created == []
    assert tuple(second.collections_existing) == REQUIRED_COLLECTIONS
    assert first.indexes_ensured == second.indexes_ensured


def test_initialize_database_creates_required_unique_and_incident_indexes() -> None:
    fake_db, collections = _make_fake_database()

    initialize_database(fake_db)

    users_calls = collections["users"].create_index.call_args_list
    assert any(
        call.args == ([("email", ASCENDING)],) and call.kwargs["unique"] is True
        for call in users_calls
    )

    cameras_calls = collections["cameras"].create_index.call_args_list
    assert any(
        call.args == ([("camera_id", ASCENDING)],) and call.kwargs["unique"] is True
        for call in cameras_calls
    )

    documents_calls = collections["documents"].create_index.call_args_list
    assert any(
        call.args == ([("document_id", ASCENDING)],) and call.kwargs["unique"] is True
        for call in documents_calls
    )

    incident_calls = collections["incidents"].create_index.call_args_list
    expected_incident_keys = [
        [("timestamp", DESCENDING)],
        [("event_type", ASCENDING)],
        [("camera_id", ASCENDING)],
        [("status", ASCENDING)],
    ]
    for keys in expected_incident_keys:
        assert any(call.args == (keys,) for call in incident_calls)


def test_initialize_database_handles_concurrent_collection_invalid() -> None:
    fake_db, _ = _make_fake_database(existing_collections=["users"])
    original_create = fake_db.create_collection.side_effect

    def flaky_create(name: str) -> MagicMock:
        if name == "cameras":
            raise CollectionInvalid("already created concurrently")
        return original_create(name)

    fake_db.create_collection.side_effect = flaky_create

    result = initialize_database(fake_db)

    assert "users" in result.collections_existing
    assert "cameras" in result.collections_existing
    assert "cameras" not in result.collections_created
    assert len(result.collections_created) == 10
