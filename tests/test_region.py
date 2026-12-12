"""Tests for region-file offset math and chunk extraction."""

from __future__ import annotations

import io

import pytest

from region_scanner.region import (
    SECTOR_BYTES,
    find_region_files,
    iter_raw_chunks,
    parse_location,
)
from tests.fixtures import build_region_bytes, make_block_entity, make_chunk_nbt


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
