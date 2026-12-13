"""Tests for configuration defaults, persistence and loading."""

from __future__ import annotations

import json

import pytest

from region_scanner import config


def test_defaults_are_complete_and_copied():
    a = config.default_config()
    b = config.default_config()
    assert set(a) == config.CONFIG_KEYS
    a["items"].append("x")
    assert b["items"] == []  # deep copy, not shared


def test_env_override_sets_config_path(isolated_config):
    # The autouse fixture points the config path at a temp file.
    assert config.user_config_path() == isolated_config


def test_ensure_user_config_creates_defaults(isolated_config):
    path = config.ensure_user_config()
    assert path.exists()
    data = json.loads(path.read_text())
    assert data["output"] == "table"
    assert data["items"] == []


def test_save_and_load_roundtrip(isolated_config):
    config.save_settings({"region_dir": "C:/world/region", "items": ["mace"], "workers": 3})
    loaded = config.load_settings()
    assert loaded["region_dir"] == "C:/world/region"
    assert loaded["items"] == ["mace"]
    assert loaded["workers"] == 3
    # Unset keys fall back to defaults.
    assert loaded["output"] == "table"
    assert loaded["tp_selector"] == "@s"


def test_load_settings_tolerates_unknown_keys(isolated_config):
    isolated_config.write_text(json.dumps({"items": ["mace"], "bogus": 1}))
    loaded = config.load_settings()
    assert loaded["items"] == ["mace"]
    assert "bogus" not in loaded


def test_load_settings_missing_file_returns_defaults(isolated_config):
    assert not isolated_config.exists()
    assert config.load_settings() == config.default_config()


def test_load_config_rejects_unknown_keys(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"nope": 1}))
    with pytest.raises(ValueError):
        config.load_config(path)


def test_presets_persist(isolated_config):
    config.save_settings({"presets": {"endgame": ["mace", "elytra"]}})
    loaded = config.load_settings()
    assert loaded["presets"]["endgame"] == ["mace", "elytra"]
