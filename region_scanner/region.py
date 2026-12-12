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
import struct
from collections.abc import Iterator
from dataclasses import dataclass
from typing import BinaryIO

#: Size of a single sector in a region file, in bytes.
SECTOR_BYTES = 4096

#: Number of chunk slots described by a region file's location table.
CHUNK_COUNT = 1024

#: Size of the location table (and of the timestamp table), in bytes.
LOCATION_TABLE_BYTES = CHUNK_COUNT * 4


@dataclass(frozen=True)
class RawChunk:
    """A single compressed chunk extracted from a region file.

    Attributes:
        index: The chunk slot (0..1023) in the region's location table.
        compression: The compression scheme byte (1=gzip, 2=zlib, 3=none).
        data: The raw, still-compressed NBT payload bytes.
    """

    index: int
    compression: int
    data: bytes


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
        compression = record_header[4]
        if length <= 1:
            continue

        payload = fileobj.read(length - 1)
        if len(payload) < length - 1:
            # Truncated payload: skip rather than hand back partial data.
            continue
        yield RawChunk(index=index, compression=compression, data=payload)


def read_region_chunks(path: str | os.PathLike[str]) -> Iterator[RawChunk]:
    """Open ``path`` and yield its chunks.

    Args:
        path: Filesystem path to a ``.mca`` region file.

    Yields:
        :class:`RawChunk` instances for each populated chunk slot.
    """
    with open(path, "rb") as fileobj:
        yield from iter_raw_chunks(fileobj)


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
