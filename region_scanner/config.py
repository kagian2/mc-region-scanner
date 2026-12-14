"""Configuration: defaults, a persisted user config file, and file loading.

Settings live in three layers that stack, lowest first:

1. :data:`DEFAULTS` -- built into the program.
2. The **persisted user config** -- a JSON file in the user's config directory
   (``%APPDATA%/mc-region-scanner/config.json`` on Windows,
   ``~/.config/mc-region-scanner/config.json`` elsewhere). It is created with
   defaults on first use and is what the GUI's Settings panel reads and writes.
3. An explicit ``--config FILE`` and/or individual command-line flags.

Every layer may set any recognised key; later layers win. The environment
variable ``MC_REGION_SCANNER_CONFIG`` overrides the persisted config path
(handy for tests and portable installs).

Example config file::

    {
        "region_dir": "C:/backups/world/region",
        "items": ["totem_of_undying", "mace", "enchanted_golden_apple"],
        "workers": 8,
        "loose": false,
        "exclude_containers": ["vault"],
        "exclude_items": ["ominous_trial_key"],
        "output": "table",
        "tp_selector": "@s",
        "presets": {"endgame": ["mace", "netherite_ingot", "elytra"]}
    }
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

#: Application name, used for the user config directory.
APP_NAME = "mc-region-scanner"

#: Environment variable that overrides the persisted config file path.
ENV_CONFIG_PATH = "MC_REGION_SCANNER_CONFIG"

#: Built-in default values for every recognised setting.
DEFAULTS: dict[str, Any] = {
    "region_dir": None,
    "items": [],
    "workers": None,
    "loose": False,
    "exclude_containers": [],
    "exclude_items": [],
    "output": "table",
    "output_file": None,
    "progress": True,
    "tp_selector": "@s",
    "presets": {},
    "window": {"width": 940, "height": 640},
    "last_folder": None,
    "theme": "Light",
}

#: Recognised configuration keys.
CONFIG_KEYS = frozenset(DEFAULTS)


def default_config() -> dict[str, Any]:
    """Return a deep copy of the built-in defaults."""
    return copy.deepcopy(DEFAULTS)


def user_config_dir() -> Path:
    """Return the directory that holds the persisted user config.

    Honors ``MC_REGION_SCANNER_CONFIG`` (its parent directory) when set.
    """
    override = os.environ.get(ENV_CONFIG_PATH)
    if override:
        return Path(override).expanduser().parent

    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return Path(base) / APP_NAME

    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path(os.path.expanduser("~")) / ".config"
    return base / APP_NAME


def user_config_path() -> Path:
    """Return the path to the persisted user config file."""
    override = os.environ.get(ENV_CONFIG_PATH)
    if override:
        return Path(override).expanduser()
    return user_config_dir() / "config.json"


def merge_defaults(data: dict[str, Any]) -> dict[str, Any]:
    """Overlay ``data`` onto a fresh copy of the defaults.

    Only recognised keys are kept; unknown keys are ignored.

    Args:
        data: Partial settings.

    Returns:
        A complete settings dictionary.
    """
    merged = default_config()
    for key, value in data.items():
        if key in CONFIG_KEYS:
            merged[key] = value
    return merged


def load_config(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Load and strictly validate an explicit JSON config file.

    Unlike :func:`load_settings`, unknown keys are rejected so a typo in a
    hand-written ``--config`` file is reported rather than silently ignored.

    Args:
        path: Path to a JSON config file.

    Returns:
        The recognised configuration values from the file (not merged with
        defaults).

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        ValueError: If the file is not a valid JSON object or has unknown keys.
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


def load_settings(path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    """Load the persisted settings, merged over the defaults.

    Missing files and unknown keys are tolerated (returning defaults for
    anything absent) so a partial or older config still works.

    Args:
        path: Config file path; defaults to :func:`user_config_path`.

    Returns:
        A complete settings dictionary.
    """
    target = Path(path) if path is not None else user_config_path()
    if not target.exists():
        return default_config()
    try:
        with open(target, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default_config()
    if not isinstance(raw, dict):
        return default_config()
    return merge_defaults(raw)


def save_settings(
    data: dict[str, Any], path: str | os.PathLike[str] | None = None
) -> Path:
    """Persist settings to disk, creating the config directory if needed.

    Args:
        data: Settings to store (merged over defaults before writing).
        path: Config file path; defaults to :func:`user_config_path`.

    Returns:
        The path written to.
    """
    target = Path(path) if path is not None else user_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(merge_defaults(data), handle, indent=4)
        handle.write("\n")
    return target


def ensure_user_config(path: str | os.PathLike[str] | None = None) -> Path:
    """Create the persisted config file with defaults if it is missing.

    Args:
        path: Config file path; defaults to :func:`user_config_path`.

    Returns:
        The path to the (now existing) config file.
    """
    target = Path(path) if path is not None else user_config_path()
    if not target.exists():
        save_settings(default_config(), target)
    return target
