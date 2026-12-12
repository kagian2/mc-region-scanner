"""Tests for item matching."""

from __future__ import annotations

from region_scanner.search import extract_item_ids, match_tile_entity, normalize_id
from tests.fixtures import make_block_entity


def test_normalize_id_strips_namespace():
    assert normalize_id("minecraft:cookie") == "cookie"
    assert normalize_id("cookie") == "cookie"


def test_extract_item_ids_finds_nested_ids():
    te = make_block_entity("minecraft:chest", 0, 0, 0, ["minecraft:mace", "minecraft:cookie"])
    ids = set(extract_item_ids(te))
    assert "minecraft:chest" in ids
    assert "minecraft:mace" in ids
    assert "minecraft:cookie" in ids


def test_match_strict_hits_contained_items():
    te = make_block_entity("minecraft:chest", 0, 0, 0, ["minecraft:mace", "minecraft:stick"])
    assert match_tile_entity(te, ["mace", "cookie"]) == ["mace"]


def test_match_strict_namespace_optional():
    te = make_block_entity("minecraft:chest", 0, 0, 0, ["minecraft:totem_of_undying"])
    assert match_tile_entity(te, ["minecraft:totem_of_undying"]) == ["totem_of_undying"]


def test_match_strict_rejects_absent_item():
    te = make_block_entity("minecraft:chest", 0, 0, 0, ["minecraft:stick"])
    assert match_tile_entity(te, ["diamond"]) == []


def test_match_loose_substring():
    te = make_block_entity("minecraft:chest", 0, 0, 0, ["minecraft:enchanted_golden_apple"])
    assert match_tile_entity(te, ["golden_apple"], loose=True) == ["golden_apple"]
    assert match_tile_entity(te, ["golden_apple"]) == []


def test_match_empty_targets():
    te = make_block_entity("minecraft:chest", 0, 0, 0, ["minecraft:mace"])
    assert match_tile_entity(te, []) == []
