"""Optional JSON configuration file support.

A config file lets users keep a stable set of options (world path, item list,
worker count, exclusions) out of the command line. Any value supplied on the
command line overrides the config file. Example ``scanner.json``::

    {
        "region_dir": "C:/backups/world/region",
        "items": ["totem_of_undying", "mace", "enchanted_golden_apple"],
        "workers": 8,
        "exclude_containers": ["vault"],
        "exclude_items": ["ominous_trial_key"],
        "loose": false
    }
"""

from __future__ import annotations

import json
import os
from typing import Any

#: Recognised configuration keys.
CONFIG_KEYS = frozenset(
    {
        "region_dir",
        "items",
        "workers",
        "exclude_containers",
        "exclude_items",
        "loose",
        "output",
        "output_file",
    }
)


def load_config(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Load and validate a JSON config file.

    Args:
        path: Path to a JSON config file.

    Returns:
        A dictionary of recognised configuration values.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        ValueError: If the file is not valid JSON or not a JSON object, or
            contains an unknown key.
    """
    with open(path, encoding="utf-8") as handle:
        try:
            raw = json.load(handle)
        except json.JSONDecodeError as exc:  # pragma: no cover - message only
            raise ValueError(f"Invalid JSON in config file {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError(f"Config file {path} must contain a JSON object.")

    unknown = set(raw) - CONFIG_KEYS
    if unknown:
        raise ValueError(
            f"Unknown config key(s): {', '.join(sorted(unknown))}. "
            f"Allowed: {', '.join(sorted(CONFIG_KEYS))}."
        )
    return raw
