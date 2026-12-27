"""Lightweight in-memory MongoDB double for isolated Phase 2 tests.

Supports unique index enforcement, ``$set``, ``$pull``, ``$in``, ``$or``,
case-insensitive ``$regex``, projection, sorting, pagination, and error injection.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError


def _matches_value(doc_val: Any, cond: Any) -> bool:
    if isinstance(cond, dict):
        if "$in" in cond:
            candidates = cond["$in"]
            if isinstance(doc_val, list):
                return any(item in candidates for item in doc_val)
            return doc_val in candidates
        if "$gt" in cond:
            return (
                isinstance(doc_val, (int, float))
                and not isinstance(doc_val, bool)
                and doc_val > cond["$gt"]
            )
        if "$regex" in cond:
            pattern = cond["$regex"]
            flags = re.IGNORECASE if "i" in cond.get("$options", "") else 0
            return isinstance(doc_val, str) and re.search(pattern, doc_val, flags) is not None
        return doc_val == cond

    if isinstance(doc_val, list):
        return cond in doc_val
    return doc_val == cond


def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, cond in query.items():
        if key == "$or":
            if not any(_matches(doc, sub) for sub in cond):
                return False
            continue
        if not _matches_value(doc.get(key), cond):
            return False
    return True


def _apply_projection(doc: dict[str, Any], projection: dict[str, int] | None) -> dict[str, Any]:
    copied = copy.deepcopy(doc)
    if not projection:
        return copied
    excludes = [k for k, v in projection.items() if v == 0]
    includes = [k for k, v in projection.items() if v == 1]
    if includes:
        out = {k: copied[k] for k in includes if k in copied}
        if "_id" in copied and projection.get("_id", 1) != 0:
            out["_id"] = copied["_id"]
        return out
    for key in excludes:
        copied.pop(key, None)
    return copied


@dataclass
class _InsertResult:
    inserted_id: ObjectId


@dataclass
class _UpdateResult:
    matched_count: int
    modified_count: int


@dataclass
class _DeleteResult:
    deleted_count: int


class FakeCursor:
    """Chainable cursor mimicking PyMongo Cursor for sort/skip/limit."""

    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    def sort(self, field: str, direction: int = 1) -> FakeCursor:
        reverse = direction == DESCENDING
        non_null = [d for d in self._docs if d.get(field) is not None]
        nulls = [d for d in self._docs if d.get(field) is None]
        non_null.sort(key=lambda d: d[field], reverse=reverse)
        self._docs = (non_null + nulls) if reverse else (nulls + non_null)
        return self

    def skip(self, count: int) -> FakeCursor:
        self._docs = self._docs[count:]
        return self

    def limit(self, count: int) -> FakeCursor:
        if count > 0:
            self._docs = self._docs[:count]
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeCollection:
    """In-memory MongoDB collection double."""

    def __init__(self, unique_fields: tuple[str, ...] = ()) -> None:
        self._docs: list[dict[str, Any]] = []
        self._unique_fields = unique_fields
        self.indexes: dict[str, Any] = {}
        self.fail_with: Exception | None = None

    def _maybe_fail(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with

    def create_index(self, keys: Any, name: str = "", unique: bool = False, **kwargs: Any) -> str:
        self._maybe_fail()
        self.indexes[name] = {"keys": keys, "unique": unique, **kwargs}
        if unique and len(keys) == 1:
            field_name = keys[0][0]
            if field_name not in self._unique_fields:
                self._unique_fields = (*self._unique_fields, field_name)
        return name

    def insert_one(self, document: dict[str, Any]) -> _InsertResult:
        self._maybe_fail()
        doc = copy.deepcopy(document)
        for field in self._unique_fields:
            if field in doc and any(d.get(field) == doc[field] for d in self._docs):
                raise DuplicateKeyError(f"Duplicate value for unique field '{field}'")
        doc.setdefault("_id", ObjectId())
        self._docs.append(doc)
        return _InsertResult(inserted_id=doc["_id"])

    def find_one(
        self,
        query: dict[str, Any],
        projection: dict[str, int] | None = None,
    ) -> dict[str, Any] | None:
        self._maybe_fail()
        for doc in self._docs:
            if _matches(doc, query):
                return _apply_projection(doc, projection)
        return None

    def find(
        self,
        query: dict[str, Any] | None = None,
        projection: dict[str, int] | None = None,
    ) -> FakeCursor:
        self._maybe_fail()
        filt = query or {}
        matched = [_apply_projection(d, projection) for d in self._docs if _matches(d, filt)]
        return FakeCursor(matched)

    def count_documents(self, query: dict[str, Any]) -> int:
        self._maybe_fail()
        return sum(1 for doc in self._docs if _matches(doc, query))

    def update_one(self, query: dict[str, Any], update: dict[str, Any]) -> _UpdateResult:
        self._maybe_fail()
        for doc in self._docs:
            if _matches(doc, query):
                if "$set" in update:
                    for key, value in update["$set"].items():
                        doc[key] = copy.deepcopy(value)
                if "$pull" in update:
                    for key, value in update["$pull"].items():
                        if isinstance(doc.get(key), list):
                            doc[key] = [x for x in doc[key] if x != value]
                return _UpdateResult(matched_count=1, modified_count=1)
        return _UpdateResult(matched_count=0, modified_count=0)

    def update_many(self, query: dict[str, Any], update: dict[str, Any]) -> _UpdateResult:
        self._maybe_fail()
        count = 0
        for doc in self._docs:
            if _matches(doc, query):
                if "$set" in update:
                    for key, value in update["$set"].items():
                        doc[key] = copy.deepcopy(value)
                if "$pull" in update:
                    for key, value in update["$pull"].items():
                        if isinstance(doc.get(key), list):
                            doc[key] = [x for x in doc[key] if x != value]
                count += 1
        return _UpdateResult(matched_count=count, modified_count=count)

    def delete_one(self, query: dict[str, Any]) -> _DeleteResult:
        self._maybe_fail()
        for idx, doc in enumerate(self._docs):
            if _matches(doc, query):
                self._docs.pop(idx)
                return _DeleteResult(deleted_count=1)
        return _DeleteResult(deleted_count=0)


class FakeDatabase:
    """In-memory MongoDB database double preconfigured with SafeSite unique constraints."""

    def __init__(self, name: str = "safesite_ai_test") -> None:
        self.name = name
        self._collections: dict[str, FakeCollection] = {
            "users": FakeCollection(unique_fields=("email",)),
            "cameras": FakeCollection(unique_fields=("camera_id",)),
            "zones": FakeCollection(unique_fields=("zone_id",)),
            "safety_rules": FakeCollection(unique_fields=("rule_id",)),
            "revoked_tokens": FakeCollection(unique_fields=("jti",)),
            "videos": FakeCollection(unique_fields=("video_id",)),
            "detections": FakeCollection(),
            "incidents": FakeCollection(unique_fields=("incident_id",)),
            "evidence": FakeCollection(unique_fields=("evidence_id",)),
            "documents": FakeCollection(unique_fields=("document_id",)),
            "document_chunks": FakeCollection(unique_fields=("chunk_id",)),
            "reports": FakeCollection(unique_fields=("report_id",)),
            "incident_explanations": FakeCollection(unique_fields=("incident_id",)),
        }

    def list_collection_names(self) -> list[str]:
        return list(self._collections.keys())

    def create_collection(self, name: str) -> FakeCollection:
        col = self._collections.setdefault(name, FakeCollection())
        return col

    def __getitem__(self, name: str) -> FakeCollection:
        return self._collections.setdefault(name, FakeCollection())
