"""Human- and machine-readable reporting of scan results.

Every renderer accepts a ``selector`` so the ``/tp`` commands can target
``@s``, a player name, or any selector the user configures.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Sequence
from typing import TextIO

from region_scanner.models import Match

#: Column order for tabular/CSV output.
CSV_FIELDS = ("x", "y", "z", "container_id", "items", "region_file", "tp_command")


def _row(match: Match, selector: str) -> list[str]:
    """Flatten a match into string cells for table/CSV output."""
    return [
        str(match.x),
        str(match.y),
        str(match.z),
        match.container_id,
        ", ".join(match.items),
        match.region_file,
        match.tp_command(selector),
    ]


def format_table(matches: Sequence[Match], selector: str = "@s") -> str:
    """Render matches as a fixed-width, aligned text table.

    Args:
        matches: The matches to render.
        selector: The ``/tp`` target selector.

    Returns:
        A multi-line string. A friendly message is returned when empty.
    """
    if not matches:
        return "No matching containers found."

    headers = ["X", "Y", "Z", "Container", "Items", "Region", "Teleport"]
    rows = [_row(m, selector) for m in matches]
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def fmt(cells: Sequence[str]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

    lines = [fmt(headers), fmt(["-" * w for w in widths])]
    lines.extend(fmt(row) for row in rows)
    return "\n".join(lines)


def format_tp_commands(matches: Iterable[Match], selector: str = "@s") -> str:
    """Return one ``/tp`` command per line, each annotated with its items."""
    return "\n".join(
        f"{m.tp_command(selector)}  # {m.container_id}: {', '.join(m.items)}"
        for m in matches
    )


def write_csv(matches: Iterable[Match], fileobj: TextIO, selector: str = "@s") -> None:
    """Write matches to ``fileobj`` as CSV with a header row.

    Args:
        matches: The matches to write.
        fileobj: An open, writable text file object (newline="" recommended).
        selector: The ``/tp`` target selector.
    """
    writer = csv.writer(fileobj)
    writer.writerow(CSV_FIELDS)
    for match in matches:
        data = match.to_dict(selector)
        data["items"] = ", ".join(match.items)
        writer.writerow([data[field] for field in CSV_FIELDS])


def write_json(matches: Iterable[Match], fileobj: TextIO, selector: str = "@s") -> None:
    """Write matches to ``fileobj`` as a pretty-printed JSON array.

    Args:
        matches: The matches to write.
        fileobj: An open, writable text file object.
        selector: The ``/tp`` target selector.
    """
    json.dump([m.to_dict(selector) for m in matches], fileobj, indent=2)
    fileobj.write("\n")
