"""Command line interface for mc-region-scanner."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from region_scanner import __version__
from region_scanner.config import load_config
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
        help="JSON config file (CLI options override its values).",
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
        help="Substring matching over raw NBT (more hits, more false positives).",
    )
    parser.add_argument(
        "-o",
        "--output",
        choices=("table", "csv", "json"),
        default="table",
        help="Output format (default: table).",
    )
    parser.add_argument(
        "-f",
        "--output-file",
        metavar="PATH",
        help="Write output to this file instead of stdout.",
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable the progress indicator.",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch the graphical interface instead of scanning on the CLI.",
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


def _resolve_options(args: argparse.Namespace) -> dict:
    """Merge config-file values with CLI arguments (CLI wins)."""
    config: dict = {}
    if args.config:
        config = load_config(args.config)

    region_dir = args.region_dir or config.get("region_dir")

    items: list[str] = []
    if args.items:
        items = list(args.items)
    elif args.items_file:
        items = _read_items_file(args.items_file)
    elif config.get("items"):
        items = list(config["items"])

    workers = args.workers if args.workers is not None else config.get("workers")

    exclude_containers = args.exclude_container or config.get("exclude_containers", [])
    exclude_items = args.exclude_item or config.get("exclude_items", [])
    loose = args.loose or bool(config.get("loose", False))
    output = args.output if args.output != "table" else config.get("output", "table")
    output_file = args.output_file or config.get("output_file")

    return {
        "region_dir": region_dir,
        "items": items,
        "workers": workers,
        "exclude_containers": list(exclude_containers),
        "exclude_items": list(exclude_items),
        "loose": loose,
        "output": output,
        "output_file": output_file,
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


def _emit(matches: Sequence[Match], output: str, output_file: str | None) -> None:
    """Write results in the requested format to a file or stdout."""
    if output_file:
        newline = "" if output == "csv" else None
        with open(output_file, "w", encoding="utf-8", newline=newline) as handle:
            if output == "csv":
                write_csv(matches, handle)
            elif output == "json":
                write_json(matches, handle)
            else:
                handle.write(format_table(matches) + "\n")
        print(f"Wrote {len(matches)} result(s) to {output_file}", file=sys.stderr)
        return

    if output == "csv":
        write_csv(matches, sys.stdout)
    elif output == "json":
        write_json(matches, sys.stdout)
    else:
        print(format_table(matches))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Argument vector (defaults to ``sys.argv[1:]``).

    Returns:
        A process exit code (0 on success).
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui:
        from region_scanner.gui import launch

        launch()
        return 0

    options = _resolve_options(args)

    if not options["region_dir"]:
        parser.error("a region directory is required (positional arg or config).")
    if not options["items"]:
        parser.error("at least one target item is required (--items/--items-file/config).")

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

    progress, close = _make_progress(len(region_files), not args.no_progress)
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
    _emit(matches, options["output"], options["output_file"])
    print(f"\nFound {len(matches)} matching container(s).", file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
