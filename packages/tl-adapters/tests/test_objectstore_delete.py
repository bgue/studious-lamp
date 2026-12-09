"""``delete`` on the fs and s3 object stores (P2-VP2 S8): additive, idempotent, key-checked."""

from __future__ import annotations

import hashlib
import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import boto3
import pytest
from moto import mock_aws
from tl_adapters.objectstore.fs import FsObjectStore
from tl_adapters.objectstore.s3 import S3ObjectStore
from tl_core.files import InvalidObjectKey, ObjectNotFound

BUCKET = "tl-test"
BODY = b"\xff\xd8\xff\xe0 a photo"
KEY = "staging/p-01J9Z6Q4W3X2Y1V0T9S8R7Q6AA"
OTHER = "staging/p-01J9Z6Q4W3X2Y1V0T9S8R7Q6BB"


@pytest.fixture(params=["fs", "s3"])
def store(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Any]:
    if request.param == "fs":
        yield FsObjectStore(tmp_path / "objects", secret=b"k")
        return
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        yield S3ObjectStore(client, BUCKET, prefix="tl/")


def put(store: Any, key: str) -> None:
    store.put(
        key,
        io.BytesIO(BODY),
        size=len(BODY),
        sha256=hashlib.sha256(BODY).hexdigest(),
        content_type="image/jpeg",
    )


def test_delete_removes_only_that_object(store: Any) -> None:
    put(store, KEY)
    put(store, OTHER)
    store.delete(KEY)
    assert store.exists(KEY) is False and store.exists(OTHER) is True
    with pytest.raises(ObjectNotFound):
        store.get(KEY)
    assert list(store.iter_keys()) == [OTHER]


def test_delete_is_idempotent(store: Any) -> None:
    put(store, KEY)
    store.delete(KEY)
    store.delete(KEY)
    store.delete("staging/never-there")
    assert list(store.iter_keys()) == []


@pytest.mark.parametrize("bad", ["", "/abs", "../up", "a/../b", "a b", "a\\b", ".hidden"])
def test_delete_refuses_a_bad_key(store: Any, bad: str) -> None:
    put(store, KEY)
    with pytest.raises(InvalidObjectKey):
        store.delete(bad)
    assert store.exists(KEY) is True
