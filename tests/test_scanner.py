"""End-to-end tests over a synthesized region file on disk."""

from __future__ import annotations

from region_scanner.scanner import scan_region_file, scan_regions
from tests.fixtures import build_region_bytes, make_block_entity, make_chunk_nbt


def _write_region(tmp_path, name="r.0.0.mca"):
    chunk_a = make_chunk_nbt(
        [
            make_block_entity("minecraft:chest", 10, 64, -20, ["minecraft:mace"]),
            make_block_entity("minecraft:barrel", 5, 70, 5, ["minecraft:stick"]),
        ]
    )
    chunk_b = make_chunk_nbt(
        [make_block_entity("minecraft:vault", 0, 0, 0, ["minecraft:trial_key"])],
        legacy=True,
    )
    region = build_region_bytes({3: chunk_a, 700: chunk_b})
    path = tmp_path / name
    path.write_bytes(region)
    return path


def test_scan_region_file_finds_target(tmp_path):
    path = _write_region(tmp_path)
    matches = scan_region_file(str(path), ["mace", "trial_key"])
    coords = {(m.x, m.y, m.z) for m in matches}
    assert (10, 64, -20) in coords
    assert (0, 0, 0) in coords  # legacy vault chunk


def test_scan_region_file_excludes_container(tmp_path):
    path = _write_region(tmp_path)
    matches = scan_region_file(
        str(path), ["mace", "trial_key"], exclude_containers=["vault"]
    )
    assert all(m.container_id != "minecraft:vault" for m in matches)
    assert any(m.container_id == "minecraft:chest" for m in matches)


def test_scan_region_file_excludes_item(tmp_path):
    path = _write_region(tmp_path)
    matches = scan_region_file(str(path), ["mace"], exclude_items=["mace"])
    assert matches == []


def test_scan_regions_single_worker(tmp_path):
    _write_region(tmp_path, "r.0.0.mca")
    _write_region(tmp_path, "r.0.1.mca")
    paths = [str(tmp_path / "r.0.0.mca"), str(tmp_path / "r.0.1.mca")]
    seen: list[int] = []
    matches = scan_regions(
        paths,
        ["mace"],
        workers=1,
        progress=lambda done, total, path: seen.append(done),
    )
    assert seen == [1, 2]
    # two region files, each with one mace chest
    assert sum(1 for m in matches if "mace" in m.items) == 2


def test_scan_regions_multiprocess(tmp_path):
    _write_region(tmp_path, "r.0.0.mca")
    paths = [str(tmp_path / "r.0.0.mca")]
    matches = scan_regions(paths, ["mace"], workers=2)
    assert any(m.items == ("mace",) for m in matches)
