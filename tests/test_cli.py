"""Tests for CLI option resolution and the end-to-end entry point."""

from __future__ import annotations

import json

import pytest

from region_scanner.cli import _resolve_options, build_parser, main
from tests.fixtures import build_region_bytes, make_block_entity, make_chunk_nbt


def _make_world(tmp_path):
    region_dir = tmp_path / "region"
    region_dir.mkdir()
    chunk = make_chunk_nbt(
        [make_block_entity("minecraft:chest", 10, 64, -20, ["minecraft:mace"])]
    )
    (region_dir / "r.0.0.mca").write_bytes(build_region_bytes({3: chunk}))
    return region_dir


def test_cli_overrides_config(tmp_path):
    config = tmp_path / "cfg.json"
    config.write_text(
        json.dumps({"region_dir": "from_config", "items": ["cookie"], "workers": 4})
    )
    parser = build_parser()
    args = parser.parse_args(["from_cli", "--items", "mace", "--config", str(config)])
    opts = _resolve_options(args)
    assert opts["region_dir"] == "from_cli"
    assert opts["items"] == ["mace"]
    assert opts["workers"] == 4  # taken from config (not given on CLI)


def test_main_writes_json(tmp_path, capsys):
    region_dir = _make_world(tmp_path)
    out = tmp_path / "out.json"
    code = main(
        [
            str(region_dir),
            "--items",
            "mace",
            "--workers",
            "1",
            "--no-progress",
            "--output",
            "json",
            "--output-file",
            str(out),
        ]
    )
    assert code == 0
    data = json.loads(out.read_text())
    assert data and data[0]["items"] == ["mace"]
    assert data[0]["tp_command"] == "/tp @s 10 64 -20"


def test_main_requires_items(tmp_path):
    region_dir = _make_world(tmp_path)
    with pytest.raises(SystemExit):
        main([str(region_dir), "--no-progress", "--workers", "1"])


def test_main_no_regions(tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    code = main([str(empty), "--items", "mace", "--no-progress"])
    assert code == 1


def test_tp_selector_flag(tmp_path):
    region_dir = _make_world(tmp_path)
    out = tmp_path / "out.json"
    main(
        [
            str(region_dir),
            "--items",
            "mace",
            "--workers",
            "1",
            "--no-progress",
            "--tp-selector",
            "Steve",
            "-o",
            "json",
            "-f",
            str(out),
        ]
    )
    data = json.loads(out.read_text())
    assert data[0]["tp_command"] == "/tp Steve 10 64 -20"


def test_save_and_use_preset(tmp_path, isolated_config):
    # Save a preset...
    main(["--items", "mace", "cookie", "--save-preset", "loot", "--list-presets"])
    from region_scanner import config

    assert config.load_settings()["presets"]["loot"] == ["mace", "cookie"]

    # ...then use it to supply the item list.
    region_dir = _make_world(tmp_path)
    out = tmp_path / "out.json"
    main(
        [
            str(region_dir),
            "--preset",
            "loot",
            "--workers",
            "1",
            "--no-progress",
            "-o",
            "json",
            "-f",
            str(out),
        ]
    )
    data = json.loads(out.read_text())
    assert data[0]["items"] == ["mace"]


def test_unknown_preset_errors(tmp_path):
    region_dir = _make_world(tmp_path)
    with pytest.raises(SystemExit):
        main([str(region_dir), "--preset", "ghost", "--no-progress"])


def test_save_config_persists(tmp_path, isolated_config):
    region_dir = _make_world(tmp_path)
    main(
        [
            str(region_dir),
            "--items",
            "mace",
            "--workers",
            "2",
            "--no-progress",
            "--save-config",
        ]
    )
    from region_scanner import config

    saved = config.load_settings()
    assert saved["region_dir"] == str(region_dir)
    assert saved["items"] == ["mace"]
    assert saved["workers"] == 2
    assert saved["progress"] is False


def test_show_config_path(capsys, isolated_config):
    code = main(["--show-config-path"])
    assert code == 0
    assert str(isolated_config) in capsys.readouterr().out
