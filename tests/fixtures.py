"""Helpers for synthesizing tiny, valid NBT chunks and region files in memory.

Real ``.mca`` files are large binaries; these builders let the tests exercise
the real decode path (compression -> NBT parse -> tile-entity extraction ->
item matching) against crafted bytes instead.
"""

from __future__ import annotations

import io
import struct
import zlib
from collections.abc import Iterable, Mapping

import nbtlib
from nbtlib import Compound, Int, List, String

from region_scanner.region import SECTOR_BYTES


def make_item(item_id: str) -> Compound:
    """Return a minimal item slot compound with the given id."""
    return Compound({"id": String(item_id), "Count": Int(1)})


def make_block_entity(
    container_id: str,
    x: int,
    y: int,
    z: int,
    item_ids: Iterable[str] = (),
) -> Compound:
    """Return a tile-entity compound with an ``Items`` list (modern layout)."""
    return Compound(
        {
            "id": String(container_id),
            "x": Int(x),
            "y": Int(y),
            "z": Int(z),
            "Items": List[Compound]([make_item(i) for i in item_ids]),
        }
    )


def make_chunk_nbt(block_entities: Iterable[Compound], *, legacy: bool = False) -> bytes:
    """Serialize a chunk root compound to uncompressed NBT bytes.

    Args:
        block_entities: Tile entities to embed.
        legacy: When ``True``, nest them under ``Level/TileEntities`` as older
            worlds do; otherwise use the modern top-level ``block_entities``.

    Returns:
        Uncompressed big-endian NBT bytes.
    """
    entities = List[Compound](list(block_entities))
    if legacy:
        root = Compound({"Level": Compound({"TileEntities": entities})})
    else:
        root = Compound({"block_entities": entities})
    nbt_file = nbtlib.File(Compound({"": root}))
    buffer = io.BytesIO()
    nbt_file.write(buffer, byteorder="big")
    return buffer.getvalue()


def build_region_bytes(chunks: Mapping[int, bytes], compression: int = 2) -> bytes:
    """Assemble a valid region file from ``{slot_index: nbt_bytes}``.

    Args:
        chunks: Mapping of chunk slot (0..1023) to *uncompressed* NBT bytes.
        compression: Compression scheme to store (2=zlib is the default).

    Returns:
        The full region-file byte string.
    """
    location_table = bytearray(SECTOR_BYTES)
    timestamp_table = bytearray(SECTOR_BYTES)
    body = bytearray()
    # First data sector sits right after the two 4 KiB header tables.
    next_sector = 2

    payloads: dict[int, bytes] = {}
    for index, nbt_bytes in chunks.items():
        if compression == 2:
            payloads[index] = zlib.compress(nbt_bytes)
        else:
            payloads[index] = nbt_bytes

    for index, payload in payloads.items():
        record = struct.pack(">I", len(payload) + 1) + bytes([compression]) + payload
        sector_count = (len(record) + SECTOR_BYTES - 1) // SECTOR_BYTES
        padded = record + b"\x00" * (sector_count * SECTOR_BYTES - len(record))
        entry = (next_sector << 8) | (sector_count & 0xFF)
        struct.pack_into(">I", location_table, index * 4, entry)
        body.extend(padded)
        next_sector += sector_count

    return bytes(location_table) + bytes(timestamp_table) + bytes(body)
