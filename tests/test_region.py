"""Tests for region-file offset math and chunk extraction."""

from __future__ import annotations

import io
import struct
import zlib

import pytest

from region_scanner.region import (
    SECTOR_BYTES,
    find_region_files,
    iter_raw_chunks,
    parse_location,
    parse_region_coords,
    read_region_chunks,
)
from tests.fixtures import build_region_bytes, make_block_entity, make_chunk_nbt


def _region_with_external_chunk(index: int) -> bytes:
    """Build a region whose one chunk is flagged as externally stored."""
    location_table = bytearray(SECTOR_BYTES)
    timestamp_table = bytearray(SECTOR_BYTES)
    # length=1 (no in-file payload) + compression byte with the external flag.
    record = struct.pack(">I", 1) + bytes([0x80 | 2])
    padded = record + b"\x00" * (SECTOR_BYTES - len(record))
    struct.pack_into(">I", location_table, index * 4, (2 << 8) | 1)
    return bytes(location_table) + bytes(timestamp_table) + padded


def test_parse_location_decodes_offset_and_size():
    # offset = 2 sectors, size = 3 sectors -> (0x000002 << 8) | 0x03
    entry = (2 << 8) | 3
    offset, size = parse_location(entry)
    assert offset == 2 * SECTOR_BYTES
    assert size == 3 * SECTOR_BYTES


def test_parse_location_empty_slot():
    assert parse_location(0) == (0, 0)


def test_iter_raw_chunks_reads_single_chunk():
    nbt = make_chunk_nbt([make_block_entity("minecraft:chest", 1, 2, 3, ["minecraft:cookie"])])
    region = build_region_bytes({5: nbt})

    chunks = list(iter_raw_chunks(io.BytesIO(region)))
    assert len(chunks) == 1
    assert chunks[0].index == 5
    assert chunks[0].compression == 2
    assert len(chunks[0].data) > 0


def test_iter_raw_chunks_skips_empty_and_truncated_header():
    assert list(iter_raw_chunks(io.BytesIO(b"\x00" * 10))) == []


def test_iter_raw_chunks_masks_external_flag():
    """A chunk with the 0x80 external flag is reported with a clean scheme."""
    region = _region_with_external_chunk(5)
    chunks = list(iter_raw_chunks(io.BytesIO(region)))
    assert len(chunks) == 1
    assert chunks[0].external is True
    assert chunks[0].compression == 2  # flag masked off
    assert chunks[0].data == b""


def test_parse_region_coords():
    assert parse_region_coords("world/region/r.0.0.mca") == (0, 0)
    assert parse_region_coords("r.-1.2.mca") == (-1, 2)
    assert parse_region_coords("not-a-region.dat") is None


def test_read_region_chunks_resolves_external_mcc(tmp_path):
    """An externally stored chunk is read from its sibling c.<x>.<z>.mcc file."""
    index = 5  # local (x=5, z=0) in region r.0.0 -> c.5.0.mcc
    nbt = make_chunk_nbt(
        [make_block_entity("minecraft:chest", 5, 64, 0, ["minecraft:cookie"])]
    )
    region_path = tmp_path / "r.0.0.mca"
    region_path.write_bytes(_region_with_external_chunk(index))
    (tmp_path / "c.5.0.mcc").write_bytes(zlib.compress(nbt))

    chunks = list(read_region_chunks(region_path))
    assert len(chunks) == 1
    assert chunks[0].external is False
    assert chunks[0].data == zlib.compress(nbt)


def test_read_region_chunks_skips_missing_mcc(tmp_path):
    """A flagged external chunk with no sibling file is skipped, not an error."""
    region_path = tmp_path / "r.0.0.mca"
    region_path.write_bytes(_region_with_external_chunk(5))
    assert list(read_region_chunks(region_path)) == []


def test_find_region_files_filters_and_sorts(tmp_path):
    (tmp_path / "r.0.0.mca").write_bytes(b"")
    (tmp_path / "r.-1.0.mca").write_bytes(b"")
    (tmp_path / "notes.txt").write_text("ignore me")
    files = find_region_files(tmp_path)
    assert [f.rsplit("\\", 1)[-1].rsplit("/", 1)[-1] for f in files] == [
        "r.-1.0.mca",
        "r.0.0.mca",
    ]


def test_find_region_files_rejects_non_directory(tmp_path):
    missing = tmp_path / "nope"
    with pytest.raises(NotADirectoryError):
        find_region_files(missing)
