"""Private development filesystem implementation; no HTTP serving or signed URLs."""

import hashlib
import os
import stat
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import UUID


class StorageFailure(Exception):
    """Object access or validation failed; do not disclose file paths."""


@dataclass(frozen=True)
class ObjectRef:
    organization: UUID
    asset: UUID

    def __post_init__(self) -> None:
        if self.organization.version != 7 or self.asset.version != 7:
            raise ValueError("Object identifiers must be UUIDv7")

    @property
    def key(self) -> str:
        return f"{self.organization}/{self.asset}/original"


@dataclass(frozen=True)
class ObjectInfo:
    size: int
    sha256: str


class PrivateStorage(Protocol):
    def put(self, ref: ObjectRef, chunks: Iterable[bytes], expected_size: int) -> ObjectInfo: ...
    def inspect(self, ref: ObjectRef, max_size: int) -> ObjectInfo: ...
    def remove(self, ref: ObjectRef) -> None: ...


class LocalPrivateStorage:
    """A write-once, private filesystem store for isolated development only.

    Provision a service-owned non-web root. No untrusted local process may write
    directories below it. The provider-independent interface never takes user paths.
    """

    def __init__(self, root: Path) -> None:
        if root.is_symlink():
            raise StorageFailure("Storage root invalid")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if root.stat().st_mode & 0o077:
            raise StorageFailure("Storage root must be private")
        self._root = root.resolve(strict=True)

    def _path(self, ref: ObjectRef, *, create: bool = False) -> Path:
        parent = self._root
        for part in (str(ref.organization), str(ref.asset)):
            parent = parent / part
            if create:
                parent.mkdir(mode=0o700, exist_ok=True)
            if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
                raise StorageFailure("Storage path invalid")
            if parent.exists() and parent.stat().st_mode & 0o077:
                raise StorageFailure("Storage directory not private")
        return parent / "original"

    def inspect(self, ref: ObjectRef, max_size: int) -> ObjectInfo:
        path = self._path(ref)
        digest = hashlib.sha256()
        size = 0
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as file:
                if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                    raise StorageFailure("Invalid object")
                while chunk := file.read(1024 * 1024):
                    size += len(chunk)
                    if size > max_size:
                        raise StorageFailure("Object exceeds authorized size")
                    digest.update(chunk)
        except OSError:
            raise StorageFailure("Object unavailable") from None
        return ObjectInfo(size, digest.hexdigest())

    def put(self, ref: ObjectRef, chunks: Iterable[bytes], expected_size: int) -> ObjectInfo:
        if expected_size < 1:
            raise StorageFailure("Invalid size")
        path = self._path(ref, create=True)
        digest = hashlib.sha256()
        size = 0
        temporary: str | None = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
                temporary = file.name
                for chunk in chunks:
                    size += len(chunk)
                    if size > expected_size:
                        raise StorageFailure("Object exceeds authorized size")
                    digest.update(chunk)
                    file.write(chunk)
                if size != expected_size:
                    raise StorageFailure("Object size does not match reservation")
                file.flush()
                os.fsync(file.fileno())
            info = ObjectInfo(size, digest.hexdigest())
            # Atomic no-replace publish; retries must contain exactly the same bytes.
            try:
                os.link(temporary, path, follow_symlinks=False)
            except FileExistsError:
                if self.inspect(ref, expected_size) != info:
                    raise StorageFailure("Object already exists with different content") from None
            return info
        except OSError:
            raise StorageFailure("Object write failed") from None
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)

    def remove(self, ref: ObjectRef) -> None:
        path = self._path(ref)
        if path.is_symlink():
            raise StorageFailure("Storage object invalid")
        try:
            path.unlink(missing_ok=True)
        except OSError:
            raise StorageFailure("Object removal failed") from None
