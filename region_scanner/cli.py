"""Command line interface for mc-region-scanner.

Settings are resolved in layers (later wins): built-in defaults, the persisted
user config file, an explicit ``--config`` file, then individual flags. The
resolved options can be written back to the persisted config with
``--save-config``, and named item lists (presets) can be saved, listed and
reused.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import Any

from region_scanner import __version__
from region_scanner.config import (
    ensure_user_config,
    load_config,
    load_settings,
    save_settings,
    user_config_path,
)
from region_scanner.models import Match
from region_scanner.region import find_region_files
from region_scanner.reporting import format_table, write_csv, write_json
from region_scanner.scanner import scan_regions

try:  # Optional dependency: a nicer progress bar when installed.
    from tqdm import tqdm
except ImportError:  # pragma: no cover - exercised only when tqdm is absent
    tqdm = None  # type: ignore[assignment]


def build_parser() -> argparse.ArgumentParser:
    """Construct the argument parser."""
    parser = argparse.ArgumentParser(
        prog="region-scanner",
        description=(
            "Scan Minecraft Anvil (.mca) region files for target items inside "
            "containers and report /tp coordinates. Run on an offline copy of "
            "your world."
        ),
    )
    parser.add_argument(
        "region_dir",
        nargs="?",
        help="Path to the world's region/ directory (contains .mca files).",
    )
    parser.add_argument(
        "-i",
        "--items",
        nargs="+",
        metavar="ITEM",
        help="Target item names (namespace optional), e.g. mace totem_of_undying.",
    )
    parser.add_argument(
        "--items-file",
        metavar="PATH",
        help="Read target items from a file, one item per line.",
    )
    parser.add_argument(
        "--preset",
        metavar="NAME",
        help="Use a saved item preset as the target list.",
    )
    parser.add_argument(
        "-w",
        "--workers",
        type=int,
        metavar="N",
        help="Worker processes (default: all CPU cores; 1 = single process).",
    )
    parser.add_argument(
        "-c",
        "--config",
        metavar="PATH",
        help="Explicit JSON config file (overrides the persisted user config).",
    )
    parser.add_argument(
        "--exclude-container",
        action="append",
        default=[],
        metavar="SUBSTR",
        help="Skip containers whose id contains this substring (repeatable).",
    )
    parser.add_argument(
        "--exclude-item",
        action="append",
        default=[],
        metavar="ITEM",
        help="Drop this item from any match (repeatable).",
    )
    parser.add_argument(
        "--loose",
        action="store_true",
        default=None,
        help="Substring matching over raw NBT (more hits, more false positives).",
    )
    parser.add_argument(
        "--tp-selector",
        metavar="SEL",
        help="Target selector for /tp commands (default: @s).",
    )
    parser.add_argument(
        "-o",
        "--output",
        choices=("table", "csv", "json"),
        default=None,
        help="Output format (default: table).",
    )
    parser.add_argument(
        "-f",
        "--output-file",
        metavar="PATH",
        help="Write output to this file instead of stdout.",
    )
    progress_group = parser.add_mutually_exclusive_group()
    progress_group.add_argument(
        "--progress",
        dest="progress",
        action="store_true",
        default=None,
        help="Force the progress indicator on.",
    )
    progress_group.add_argument(
        "--no-progress",
        dest="progress",
        action="store_false",
        default=None,
        help="Disable the progress indicator.",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch the graphical interface instead of scanning on the CLI.",
    )
    parser.add_argument(
        "--save-preset",
        metavar="NAME",
        help="Save the resolved item list as a named preset, then continue.",
    )
    parser.add_argument(
        "--list-presets",
        action="store_true",
        help="Print the saved preset names and exit.",
    )
    parser.add_argument(
        "--save-config",
        action="store_true",
        help="Write the resolved options back to the persisted user config.",
    )
    parser.add_argument(
        "--show-config-path",
        action="store_true",
        help="Print the persisted user config file path and exit.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _read_items_file(path: str) -> list[str]:
    """Read non-empty, non-comment lines from an items file."""
    with open(path, encoding="utf-8") as handle:
        return [
            line.strip()
            for line in handle
            if line.strip() and not line.lstrip().startswith("#")
        ]


def _resolve_options(
    args: argparse.Namespace, settings: dict[str, Any] | None = None
) -> dict:
    """Resolve effective options from defaults, config and CLI flags.

    Args:
        args: Parsed command-line arguments.
        settings: Base settings (defaults merged with the persisted/explicit
            config). When ``None`` they are loaded from disk.

    Returns:
        A dictionary of fully-resolved options plus the ``presets`` map.
    """
    if settings is None:
        settings = load_settings()
        if args.config:
            settings.update(load_config(args.config))

    presets: dict[str, list[str]] = dict(settings.get("presets", {}))

    items: list[str] = []
    if args.items:
        items = list(args.items)
    elif args.items_file:
        items = _read_items_file(args.items_file)
    elif args.preset:
        if args.preset not in presets:
            raise KeyError(args.preset)
        items = list(presets[args.preset])
    elif settings.get("items"):
        items = list(settings["items"])

    def pick(flag: Any, key: str) -> Any:
        return flag if flag is not None else settings.get(key)

    return {
        "region_dir": args.region_dir or settings.get("region_dir"),
        "items": items,
        "workers": pick(args.workers, "workers"),
        "exclude_containers": list(
            args.exclude_container or settings.get("exclude_containers", [])
        ),
        "exclude_items": list(args.exclude_item or settings.get("exclude_items", [])),
        "loose": bool(pick(args.loose, "loose")),
        "output": pick(args.output, "output") or "table",
        "output_file": args.output_file or settings.get("output_file"),
        "progress": bool(pick(args.progress, "progress")),
        "tp_selector": pick(args.tp_selector, "tp_selector") or "@s",
        "presets": presets,
    }


def _make_progress(total: int, enabled: bool):
    """Return a ``(callback, close)`` pair for progress reporting."""
    if not enabled or total == 0:
        return (None, lambda: None)

    if tqdm is not None:
        bar = tqdm(total=total, unit="file", desc="Scanning", file=sys.stderr)

        def callback(completed: int, _total: int, _path: str) -> None:
            bar.update(1)

        return (callback, bar.close)

    def callback(completed: int, total_: int, _path: str) -> None:
        print(f"\rScanning {completed}/{total_} region files...", end="", file=sys.stderr)

    def close() -> None:
        print("", file=sys.stderr)

    return (callback, close)


def _emit(
    matches: Sequence[Match], output: str, output_file: str | None, selector: str
) -> None:
    """Write results in the requested format to a file or stdout."""
    if output_file:
        newline = "" if output == "csv" else None
        with open(output_file, "w", encoding="utf-8", newline=newline) as handle:
            if output == "csv":
                write_csv(matches, handle, selector)
            elif output == "json":
                write_json(matches, handle, selector)
            else:
                handle.write(format_table(matches, selector) + "\n")
        print(f"Wrote {len(matches)} result(s) to {output_file}", file=sys.stderr)
        return

    if output == "csv":
        write_csv(matches, sys.stdout, selector)
    elif output == "json":
        write_json(matches, sys.stdout, selector)
    else:
        print(format_table(matches, selector))


def _persist(options: dict) -> None:
    """Write the resolved options back to the persisted user config."""
    settings = load_settings()
    for key in (
        "region_dir",
        "items",
        "workers",
        "exclude_containers",
        "exclude_items",
        "loose",
        "output",
        "output_file",
        "progress",
        "tp_selector",
        "presets",
    ):
        settings[key] = options[key]
    path = save_settings(settings)
    print(f"Saved configuration to {path}", file=sys.stderr)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Argument vector (defaults to ``sys.argv[1:]``).

    Returns:
        A process exit code (0 on success).
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    # Make sure a persisted config exists so the file is discoverable/editable.
    ensure_user_config()

    if args.show_config_path:
        print(user_config_path())
        return 0

    if args.gui:
        from region_scanner.gui import launch

        launch()
        return 0

    settings = load_settings()
    if args.config:
        settings.update(load_config(args.config))

    try:
        options = _resolve_options(args, settings)
    except KeyError as exc:
        parser.error(f"unknown preset: {exc.args[0]}")

    if args.save_preset:
        if not options["items"]:
            parser.error("--save-preset needs an item list (--items/--items-file).")
        options["presets"][args.save_preset] = list(options["items"])
        settings["presets"] = options["presets"]
        save_settings(settings)
        print(
            f"Saved preset '{args.save_preset}' with {len(options['items'])} item(s).",
            file=sys.stderr,
        )

    if args.list_presets:
        presets = options["presets"]
        if not presets:
            print("No saved presets.", file=sys.stderr)
        for name, items in sorted(presets.items()):
            print(f"{name}: {', '.join(items)}")
        return 0

    if args.save_config:
        _persist(options)

    if not options["region_dir"]:
        parser.error("a region directory is required (positional arg or config).")
    if not options["items"]:
        parser.error("at least one target item is required (--items/--items-file/--preset/config).")

    try:
        region_files = find_region_files(options["region_dir"])
    except NotADirectoryError as exc:
        parser.error(str(exc))

    if not region_files:
        print(f"No .mca files found in {options['region_dir']}", file=sys.stderr)
        return 1

    print(
        f"Scanning {len(region_files)} region file(s) for "
        f"{len(options['items'])} target item(s)...",
        file=sys.stderr,
    )

    progress, close = _make_progress(len(region_files), options["progress"])
    try:
        matches = scan_regions(
            region_files,
            options["items"],
            workers=options["workers"],
            loose=options["loose"],
            exclude_containers=options["exclude_containers"],
            exclude_items=options["exclude_items"],
            progress=progress,
        )
    finally:
        close()

    matches.sort(key=lambda m: (m.region_file, m.x, m.y, m.z))
    _emit(matches, options["output"], options["output_file"], options["tp_selector"])
    print(f"\nFound {len(matches)} matching container(s).", file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
