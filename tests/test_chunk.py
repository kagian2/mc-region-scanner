"""Tests for chunk decompression and NBT decoding."""

from __future__ import annotations

import gzip
import zlib

import pytest

from region_scanner.chunk import (
    decompress_chunk,
    extract_tile_entities,
    get_root,
    parse_chunk_nbt,
)
from tests.fixtures import make_block_entity, make_chunk_nbt


def test_decompress_zlib_gzip_and_none():
    payload = b"hello nbt"
    assert decompress_chunk(2, zlib.compress(payload)) == payload
    assert decompress_chunk(1, gzip.compress(payload)) == payload
    assert decompress_chunk(3, payload) == payload


def test_decompress_lz4():
    """Scheme 4 (LZ4 frame, 1.20.5+) round-trips when the lz4 package is present."""
    lz4_frame = pytest.importorskip("lz4.frame")
    payload = b"hello nbt from a big chunk"
    assert decompress_chunk(4, lz4_frame.compress(payload)) == payload


def test_decompress_unknown_scheme_raises():
    with pytest.raises(ValueError):
        decompress_chunk(99, b"x")


def test_parse_modern_block_entities_roundtrip():
    nbt = make_chunk_nbt([make_block_entity("minecraft:barrel", 10, 64, -5, ["minecraft:mace"])])
    root = get_root(parse_chunk_nbt(nbt))
    entities = extract_tile_entities(root)
    assert len(entities) == 1
    assert str(entities[0]["id"]) == "minecraft:barrel"


def test_parse_legacy_tile_entities():
    nbt = make_chunk_nbt(
        [make_block_entity("minecraft:chest", 1, 1, 1, ["minecraft:cookie"])],
        legacy=True,
    )
    root = get_root(parse_chunk_nbt(nbt))
    entities = extract_tile_entities(root)
    assert len(entities) == 1
    assert int(entities[0]["x"]) == 1


def test_extract_tile_entities_empty_when_absent():
    nbt = make_chunk_nbt([])
    root = get_root(parse_chunk_nbt(nbt))
    assert extract_tile_entities(root) == []
