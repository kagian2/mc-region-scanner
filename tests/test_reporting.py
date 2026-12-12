"""Tests for result formatting and export."""

from __future__ import annotations

import csv
import io
import json

from region_scanner.models import Match
from region_scanner.reporting import (
    format_table,
    format_tp_commands,
    write_csv,
    write_json,
)


def _sample() -> list[Match]:
    return [
        Match(10, 64, -20, "minecraft:chest", ("mace",), "r.0.0.mca"),
        Match(-3, 70, 128, "minecraft:barrel", ("cookie", "mace"), "r.-1.0.mca"),
    ]


def test_tp_command_format():
    m = Match(1, 2, 3, "minecraft:chest", ("mace",), "r.mca")
    assert m.tp_command() == "/tp @s 1 2 3"
    assert m.tp_command("Steve") == "/tp Steve 1 2 3"


def test_format_table_contains_coordinates_and_header():
    text = format_table(_sample())
    assert "Container" in text
    assert "/tp @s 10 64 -20" in text


def test_format_table_empty():
    assert format_table([]) == "No matching containers found."


def test_format_tp_commands():
    text = format_tp_commands(_sample())
    assert "/tp @s 10 64 -20  # minecraft:chest: mace" in text


def test_write_csv_roundtrip():
    buffer = io.StringIO()
    write_csv(_sample(), buffer)
    buffer.seek(0)
    rows = list(csv.reader(buffer))
    assert rows[0] == ["x", "y", "z", "container_id", "items", "region_file", "tp_command"]
    assert rows[1][0] == "10"
    assert rows[2][4] == "cookie, mace"


def test_write_json_roundtrip():
    buffer = io.StringIO()
    write_json(_sample(), buffer)
    data = json.loads(buffer.getvalue())
    assert len(data) == 2
    assert data[0]["items"] == ["mace"]
    assert data[0]["tp_command"] == "/tp @s 10 64 -20"
