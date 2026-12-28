"""Model versions on disk."""

import json

import pytest

from app.adapters.local.file_model_store import FileModelStore
from app.domain.errors import NotFound


@pytest.fixture
def store(tmp_path, clock) -> FileModelStore:
    return FileModelStore(tmp_path, clock)


def test_empty_store(store) -> None:
    assert store.load("showup") is None
    assert store.history("showup") == []
    with pytest.raises(NotFound):
        store.rollback("showup")


def test_versions_and_rollback(store, clock) -> None:
    first = store.save("showup", {"bias": 1, "metrics": {"test_auc": 0.6}})
    second = store.save("showup", {"bias": 2, "metrics": {"test_auc": 0.7}})  # same second
    assert first == "showup-2026-12-22T08-00-00" and second > first
    clock.advance(minutes=5)
    rejected = store.save("showup", {"bias": 3, "metrics": {"promoted": False}}, make_current=False)
    assert store.load("showup") == {"bias": 2, "metrics": {"test_auc": 0.7}, "version": second}
    assert [h["version"] for h in store.history("showup")] == [first, second, rejected]
    assert store.rollback("showup") == first
    assert store.load("showup")["bias"] == 1
    with pytest.raises(NotFound):
        store.rollback("showup")
    assert store.load("campaign") is None


def test_rollback_skips_models_that_were_never_used(store, clock) -> None:
    for bias, promoted in ((1, True), (2, False), (3, True)):
        store.save("showup", {"bias": bias, "metrics": {"promoted": promoted}}, promoted)
        clock.advance(minutes=1)
    store.rollback("showup")
    assert store.load("showup")["bias"] == 1


def test_damaged_files_count_as_no_model(store, tmp_path) -> None:
    version = store.save("showup", {"bias": 1})
    (tmp_path / "showup" / f"{version}.json").write_text("{half", encoding="utf-8")
    assert store.load("showup") is None
    (tmp_path / "showup" / "current.json").write_text(json.dumps([1]), encoding="utf-8")
    assert store.load("showup") is None
