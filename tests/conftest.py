"""Shared pytest configuration and fixtures."""

from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from region_scanner.config import ENV_CONFIG_PATH  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Redirect the persisted user config to a temp file for every test.

    This keeps the suite from reading or writing the real user config
    directory (e.g. %APPDATA%), making the CLI/config tests hermetic.
    """
    config_file = tmp_path / "config.json"
    monkeypatch.setenv(ENV_CONFIG_PATH, str(config_file))
    return config_file
