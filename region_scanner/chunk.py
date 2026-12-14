"""Chunk decompression and NBT decoding.

Chunk payloads inside a region file are compressed NBT. This module turns raw
bytes into an in-memory :class:`nbtlib.Compound` tree and locates the chunk's
block/tile entities across both modern and legacy world formats.

Unlike the original single-file script this parses NBT straight from an
:class:`io.BytesIO` buffer via :meth:`nbtlib.File.parse`, avoiding a temporary
file per chunk. That is both faster (no disk round-trip per chunk) and more
robust (no stray temp files to leak on crash).
"""

from __future__ import annotations

import gzip
import io
import zlib
from typing import Any

import nbtlib

#: Compression scheme: gzip (RFC 1952).
COMPRESSION_GZIP = 1
#: Compression scheme: zlib/deflate (RFC 1950). The common case.
COMPRESSION_ZLIB = 2
#: Compression scheme: uncompressed NBT.
COMPRESSION_NONE = 3
#: Compression scheme: LZ4 frame format (Minecraft 1.20.5+ / 24w04a option).
COMPRESSION_LZ4 = 4


def decompress_chunk(compression: int, data: bytes) -> bytes:
    """Decompress a raw chunk payload.

    Supports every scheme a modern Anvil world may use: gzip (1), zlib (2),
    uncompressed (3) and LZ4 (4, added in 1.20.5). The region reader masks off
    the external-storage flag before calling this.

    Args:
        compression: The compression scheme byte from the region file.
        data: The compressed payload bytes.

    Returns:
        The decompressed NBT bytes.

    Raises:
        ValueError: If the compression scheme is not recognised, or LZ4 is used
            but the optional ``lz4`` package is not installed.
    """
    if compression == COMPRESSION_ZLIB:
        return zlib.decompress(data)
    if compression == COMPRESSION_GZIP:
        return gzip.decompress(data)
    if compression == COMPRESSION_NONE:
        return data
    if compression == COMPRESSION_LZ4:
        try:
            import lz4.frame
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise ValueError(
                "Chunk uses LZ4 compression; install the optional 'lz4' package "
                "(pip install lz4) to scan this world."
            ) from exc
        return lz4.frame.decompress(data)
    raise ValueError(f"Unsupported chunk compression scheme: {compression}")


def parse_chunk_nbt(data: bytes) -> nbtlib.File:
    """Parse decompressed chunk bytes into an NBT structure in memory.

    Args:
        data: Decompressed, uncompressed NBT bytes.

    Returns:
        The parsed :class:`nbtlib.File` (a mapping whose single key is the
        root tag's name, usually an empty string).
    """
    return nbtlib.File.parse(io.BytesIO(data), byteorder="big")


def get_root(nbt_file: Any) -> Any:
    """Return the meaningful root compound of a parsed chunk.

    NBT files wrap their payload under a (usually empty) name. This unwraps
    that layer when present and otherwise returns the structure unchanged.

    Args:
        nbt_file: A parsed :class:`nbtlib.File` or compound.

    Returns:
        The inner root compound.
    """
    try:
        inner = nbt_file.get("")
    except AttributeError:
        return nbt_file
    return inner if inner is not None else nbt_file


def extract_tile_entities(root: Any) -> list[Any]:
    """Collect the block/tile entities from a chunk root compound.

    Handles both the modern ``block_entities`` layout (1.18+) and the legacy
    ``TileEntities`` layout, whether those live at the chunk root or nested
    under a ``Level`` compound.

    Args:
        root: The chunk's root compound (see :func:`get_root`).

    Returns:
        A list of tile-entity compounds, empty if the chunk has none.
    """
    candidates = [root]
    try:
        level = root.get("Level")
    except AttributeError:
        level = None
    if level is not None:
        candidates.append(level)

    for container in candidates:
        for key in ("block_entities", "TileEntities"):
            try:
                value = container.get(key)
            except AttributeError:
                continue
            if value:
                return list(value)
    return []
