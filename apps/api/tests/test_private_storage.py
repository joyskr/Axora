import hashlib
from uuid import uuid7

import pytest

from axora_api.media.storage import LocalPrivateStorage, ObjectRef, StorageFailure


def test_private_write_once_integrity_and_isolation(tmp_path):
    storage = LocalPrivateStorage(tmp_path / "private")
    first, other = ObjectRef(uuid7(), uuid7()), ObjectRef(uuid7(), uuid7())
    result = storage.put(first, [b"abc", b"def"], 6)
    assert result.size == 6
    assert result.sha256 == hashlib.sha256(b"abcdef").hexdigest()
    assert storage.put(first, [b"abcdef"], 6) == result
    with pytest.raises(StorageFailure):
        storage.put(first, [b"xxxxxx"], 6)
    with pytest.raises(StorageFailure):
        storage.inspect(other, 6)
    with pytest.raises(StorageFailure):
        storage.inspect(first, 5)
    assert storage.inspect(first, 6) == result
    storage.remove(first)
    storage.remove(first)
    with pytest.raises(StorageFailure):
        storage.inspect(first, 6)


def test_size_mismatch_and_symlink_fail_closed(tmp_path):
    root = tmp_path / "private"
    storage = LocalPrivateStorage(root)
    ref = ObjectRef(uuid7(), uuid7())
    for data in (b"short", b"much-too-long"):
        with pytest.raises(StorageFailure):
            storage.put(ref, [data], 6)
        with pytest.raises(StorageFailure):
            storage.inspect(ref, 6)
    target = tmp_path / "outside"
    target.write_bytes(b"abcdef")
    (root / ref.key).symlink_to(target)
    with pytest.raises(StorageFailure):
        storage.inspect(ref, 6)
    with pytest.raises(StorageFailure):
        storage.remove(ref)
    assert target.read_bytes() == b"abcdef"
