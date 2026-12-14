"""Reader for Minecraft Anvil (``.mca``) region files.

A region file stores up to ``32 x 32 = 1024`` chunks. Its layout is::

    [ 4 KiB location table ][ 4 KiB timestamp table ][ chunk sectors... ]

The location table holds 1024 big-endian 32-bit entries. In each entry the
high 3 bytes are the chunk's offset measured in 4 KiB sectors and the low byte
is the chunk's length, also in sectors. An all-zero entry means the chunk is
not present.

Each chunk begins with a 4-byte big-endian length followed by a 1-byte
compression scheme and ``length - 1`` bytes of (compressed) NBT payload.

The functions here are deliberately pure/streamable so that the offset
arithmetic can be unit-tested with crafted bytes and the chunk extraction can
be reused by the scanner without pulling in NBT or multiprocessing concerns.
"""

from __future__ import annotations

import os
import re
import struct
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import BinaryIO

#: Size of a single sector in a region file, in bytes.
SECTOR_BYTES = 4096

#: Bit set on the compression byte when a chunk is stored in an external
#: ``c.<x>.<z>.mcc`` file (oversized chunks, Minecraft 1.15+/Anvil).
EXTERNAL_FLAG = 0x80

#: Region filename pattern ``r.<rx>.<rz>.mca``.
_REGION_NAME_RE = re.compile(r"r\.(-?\d+)\.(-?\d+)\.mca$", re.IGNORECASE)

#: Number of chunk slots described by a region file's location table.
CHUNK_COUNT = 1024

#: Size of the location table (and of the timestamp table), in bytes.
LOCATION_TABLE_BYTES = CHUNK_COUNT * 4


@dataclass(frozen=True)
class RawChunk:
    """A single compressed chunk extracted from a region file.

    Attributes:
        index: The chunk slot (0..1023) in the region's location table.
        compression: The compression scheme (1=gzip, 2=zlib, 3=none, 4=LZ4),
            with the external-storage flag already masked off.
        data: The raw, still-compressed NBT payload bytes. Empty when
            ``external`` is set and the sibling ``.mcc`` could not be read.
        external: ``True`` if the chunk is stored in a sibling ``.mcc`` file.
    """

    index: int
    compression: int
    data: bytes
    external: bool = False


def parse_location(entry: int) -> tuple[int, int]:
    """Decode a location-table entry into a byte offset and byte size.

    Args:
        entry: A 32-bit unsigned integer from the location table.

    Returns:
        A ``(offset_bytes, size_bytes)`` tuple. Both are ``0`` for an empty
        slot.
    """
    offset_sectors = entry >> 8
    size_sectors = entry & 0xFF
    return offset_sectors * SECTOR_BYTES, size_sectors * SECTOR_BYTES


def iter_raw_chunks(fileobj: BinaryIO) -> Iterator[RawChunk]:
    """Yield every present chunk from an open region file object.

    The file object must be positioned at the start of the region file and
    opened in binary mode. Malformed or truncated chunk records are skipped
    rather than raising, so a partially corrupt region still yields its
    readable chunks.

    Args:
        fileobj: A binary file-like object seeked to position 0.

    Yields:
        :class:`RawChunk` instances for each populated chunk slot.
    """
    header = fileobj.read(LOCATION_TABLE_BYTES)
    if len(header) < LOCATION_TABLE_BYTES:
        return

    for index in range(CHUNK_COUNT):
        (entry,) = struct.unpack_from(">I", header, index * 4)
        if entry == 0:
            continue
        offset, size = parse_location(entry)
        if offset == 0 or size == 0:
            continue

        fileobj.seek(offset)
        record_header = fileobj.read(5)
        if len(record_header) < 5:
            continue
        (length,) = struct.unpack_from(">I", record_header, 0)
        raw_compression = record_header[4]
        external = bool(raw_compression & EXTERNAL_FLAG)
        compression = raw_compression & ~EXTERNAL_FLAG
        if length <= 1 and not external:
            continue

        if external:
            # The payload lives in a sibling c.<x>.<z>.mcc file; the caller
            # (read_region_chunks) resolves and fills it in.
            yield RawChunk(index=index, compression=compression, data=b"", external=True)
            continue

        payload = fileobj.read(length - 1)
        if len(payload) < length - 1:
            # Truncated payload: skip rather than hand back partial data.
            continue
        yield RawChunk(index=index, compression=compression, data=payload)


def parse_region_coords(path: str | os.PathLike[str]) -> tuple[int, int] | None:
    """Return the ``(region_x, region_z)`` from an ``r.<x>.<z>.mca`` filename."""
    match = _REGION_NAME_RE.search(os.path.basename(os.fspath(path)))
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def _external_chunk_path(
    region_path: str | os.PathLike[str],
    region_coords: tuple[int, int] | None,
    index: int,
) -> str | None:
    """Return the sibling ``c.<x>.<z>.mcc`` path for an externally stored chunk."""
    if region_coords is None:
        return None
    region_x, region_z = region_coords
    local_x, local_z = index % 32, index // 32
    chunk_x = region_x * 32 + local_x
    chunk_z = region_z * 32 + local_z
    directory = os.path.dirname(os.fspath(region_path))
    return os.path.join(directory, f"c.{chunk_x}.{chunk_z}.mcc")


def read_region_chunks(path: str | os.PathLike[str]) -> Iterator[RawChunk]:
    """Open ``path`` and yield its chunks.

    Chunks stored externally (oversized, in a sibling ``c.<x>.<z>.mcc`` file)
    are resolved transparently so they are scanned like any other chunk.

    Args:
        path: Filesystem path to a ``.mca`` region file.

    Yields:
        :class:`RawChunk` instances for each populated chunk slot.
    """
    region_coords = parse_region_coords(path)
    with open(path, "rb") as fileobj:
        for chunk in iter_raw_chunks(fileobj):
            if not chunk.external:
                yield chunk
                continue
            mcc_path = _external_chunk_path(path, region_coords, chunk.index)
            if not mcc_path or not os.path.isfile(mcc_path):
                continue
            try:
                with open(mcc_path, "rb") as mcc:
                    data = mcc.read()
            except OSError:
                continue
            if data:
                yield replace(chunk, data=data, external=False)


def find_region_files(region_dir: str | os.PathLike[str]) -> list[str]:
    """Return a sorted list of ``.mca`` files inside ``region_dir``.

    Args:
        region_dir: Directory expected to contain region files.

    Returns:
        Absolute paths to every ``*.mca`` file, sorted by name.

    Raises:
        NotADirectoryError: If ``region_dir`` is not an existing directory.
    """
    if not os.path.isdir(region_dir):
        raise NotADirectoryError(f"Not a directory: {region_dir}")
    files = [
        os.path.join(region_dir, name)
        for name in os.listdir(region_dir)
        if name.endswith(".mca")
    ]
    return sorted(files)
