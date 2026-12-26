"""Describe upload parameters and bind transport-owned binary streams.

File declares an inclusive byte limit. UploadFile wraps a stream and its reported size,
exposing thread-offloaded read, seek, tell and close operations and an asynchronous
context manager. A filename and media type are metadata, not proof of content.

FileParameter.bind measures a seekable stream, rewinds it and checks both the measured
and declared sizes. A bytes parameter consumes a checked copy; a handle parameter
receives the rewound wrapper. The mapping binder rejects unexpected or missing uploads.
The adapter owns stream closure and must keep the stream open while it is needed.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, BinaryIO

from annotated_doc import Doc

from ._dataclass import dataclass
from .concurrency import run_in_threadpool
from .exceptions import CommandErrorCode as Code
from .exceptions import CommandException


@dataclass(frozen=True, slots=True)
class File:
    """Require a transport upload instead of an argument in JSON."""

    max_bytes: Annotated[int, Doc("Inclusive byte limit for this parameter.")] = 16 * 1024 * 1024

    def __post_init__(self) -> None:
        """Reject non-positive limits before command registration."""
        if type(self.max_bytes) is not int or self.max_bytes <= 0:
            raise ValueError("max_bytes must be greater than zero")


@dataclass(slots=True, eq=False, init=False)
class UploadFile:
    """Wrap a seekable binary stream; async methods offload blocking I/O."""

    file: Annotated[BinaryIO, Doc("Open binary stream supplied by the transport.")]
    filename: Annotated[str | None, Doc("Untrusted original filename.")]
    content_type: Annotated[str | None, Doc("Unverified media type.")]
    size: Annotated[int, Doc("Expected byte count.")]

    def __init__(
        self,
        file: BinaryIO,
        *,
        filename: str | None = None,
        content_type: str | None = None,
        size: int,
    ) -> None:
        """Keep metadata keyword-only even on Python 3.9."""
        self.file = file
        self.filename = filename
        self.content_type = content_type
        self.size = size
        if type(self.size) is not int or self.size < 0:
            raise ValueError("File size must be a non-negative integer")

    @property
    def closed(self) -> Annotated[bool, Doc("Whether the stream has been closed.")]:
        """Read the underlying stream state."""
        return self.file.closed

    async def read(
        self, size: Annotated[int, Doc("Maximum bytes or -1 for all remaining data.")] = -1
    ) -> Annotated[bytes, Doc("Data read at the cursor.")]:
        """Read from the current offset."""
        return await run_in_threadpool(self.file.read, size)

    async def seek(self, offset: Annotated[int, Doc("Absolute byte offset.")]) -> None:
        """Move the stream cursor."""
        await run_in_threadpool(self.file.seek, offset)

    async def tell(self) -> Annotated[int, Doc("Current byte offset.")]:
        """Return the stream position."""
        return await run_in_threadpool(self.file.tell)

    async def close(self) -> None:
        """Release the stream."""
        await run_in_threadpool(self.file.close)

    async def __aenter__(self) -> UploadFile:
        """Use the upload as an async context manager."""
        return self

    async def __aexit__(self, *args: object) -> None:
        """Close on exit, including exceptional exit."""
        await self.close()


@dataclass(frozen=True, slots=True)
class FileParameter:
    """Compiled policy for one upload."""

    as_bytes: Annotated[bool, Doc("Read the upload eagerly instead of passing its handle.")]
    max_bytes: Annotated[int, Doc("Maximum accepted file length.")]

    def bind(
        self, upload: Annotated[UploadFile, Doc("Transport-owned upload.")]
    ) -> Annotated[bytes | UploadFile, Doc("Checked argument for the handler.")]:
        """Check actual length, not only transport metadata, and rewind the stream."""
        try:
            if not isinstance(upload, UploadFile) or upload.closed:
                raise ValueError
            stream = upload.file
            length = stream.seek(0, 2)
            stream.seek(0)
            if max(length, upload.size) > self.max_bytes:
                raise CommandException(
                    Code.FILE_TOO_LARGE, "Upload exceeds size limit.", {"max_bytes": self.max_bytes}
                )
            if length != upload.size:
                raise ValueError
            if not self.as_bytes:
                return upload
            data = stream.read(length + 1)
            if not isinstance(data, bytes) or len(data) != length:
                raise ValueError
            return data
        except CommandException:
            raise
        except Exception as error:
            raise CommandException(Code.INVALID_FILE, "Invalid or unreadable upload.") from error


def _bind_files(
    parameters: dict[str, FileParameter], files: Mapping[str, UploadFile] | None
) -> dict[str, UploadFile | bytes]:
    """Match uploads by exact Python parameter name."""
    uploads = {} if files is None else files
    if not isinstance(uploads, Mapping) or uploads.keys() - parameters.keys():
        raise CommandException(Code.INVALID_FILE, "Unexpected uploaded files.")
    result = {}
    for name, policy in parameters.items():
        if name not in uploads:
            raise CommandException(Code.FILE_REQUIRED, f"File '{name}' is required.")
        result[name] = policy.bind(uploads[name])
    return result
