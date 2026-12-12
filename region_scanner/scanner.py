"""Scan orchestration, including the multiprocessing driver.

The public entry point is :func:`scan_regions`, which fans region files out
across a :class:`~concurrent.futures.ProcessPoolExecutor` and collects
:class:`~region_scanner.models.Match` results. The per-file worker
(:func:`scan_region_file`) is a module-level function so it pickles cleanly to
worker processes.
"""

from __future__ import annotations

import functools
import os
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import cpu_count

from region_scanner.chunk import (
    decompress_chunk,
    extract_tile_entities,
    get_root,
    parse_chunk_nbt,
)
from region_scanner.models import Match
from region_scanner.region import read_region_chunks
from region_scanner.search import match_tile_entity

#: Signature of a progress callback: ``(completed, total, current_path)``.
ProgressCallback = Callable[[int, int, str], None]


def scan_region_file(
    path: str,
    targets: Sequence[str],
    *,
    loose: bool = False,
    exclude_containers: Sequence[str] = (),
    exclude_items: Sequence[str] = (),
) -> list[Match]:
    """Scan one region file and return the matching containers.

    All per-chunk errors (bad compression, malformed NBT) are swallowed so a
    single damaged chunk never aborts the whole file.

    Args:
        path: Path to a ``.mca`` region file.
        targets: Target item names to search for.
        loose: Use substring matching (see :func:`region_scanner.search`).
        exclude_containers: Skip containers whose ID contains any of these
            substrings (e.g. ``vault``).
        exclude_items: Drop these item names from any match.

    Returns:
        A list of :class:`Match` objects for this file (possibly empty).
    """
    matches: list[Match] = []
    region_name = os.path.basename(path)
    exclude_items_set = set(exclude_items)

    try:
        for raw in read_region_chunks(path):
            try:
                data = decompress_chunk(raw.compression, raw.data)
                root = get_root(parse_chunk_nbt(data))
                for tile_entity in extract_tile_entities(root):
                    found = match_tile_entity(tile_entity, targets, loose=loose)
                    if not found:
                        continue

                    container_id = str(tile_entity.get("id", "unknown"))
                    if any(token in container_id for token in exclude_containers):
                        continue

                    found = [item for item in found if item not in exclude_items_set]
                    if not found:
                        continue

                    matches.append(
                        Match(
                            x=int(tile_entity.get("x", 0)),
                            y=int(tile_entity.get("y", 0)),
                            z=int(tile_entity.get("z", 0)),
                            container_id=container_id,
                            items=tuple(found),
                            region_file=region_name,
                        )
                    )
            except Exception:
                # Skip unreadable chunks but keep scanning the file.
                continue
    except Exception:
        # Skip unreadable files but let other files proceed.
        pass

    return matches


def scan_regions(
    paths: Iterable[str],
    targets: Sequence[str],
    *,
    workers: int | None = None,
    loose: bool = False,
    exclude_containers: Sequence[str] = (),
    exclude_items: Sequence[str] = (),
    progress: ProgressCallback | None = None,
) -> list[Match]:
    """Scan many region files, in parallel, and collect all matches.

    Args:
        paths: Region file paths to scan.
        targets: Target item names to search for.
        workers: Worker process count. ``None`` or ``0`` uses all CPU cores;
            ``1`` runs in-process (handy for debugging and tests).
        loose: Use substring matching.
        exclude_containers: Container-ID substrings to skip.
        exclude_items: Item names to drop from matches.
        progress: Optional callback invoked after each file completes.

    Returns:
        All matches from all files, aggregated.
    """
    path_list = list(paths)
    total = len(path_list)
    if workers is None or workers <= 0:
        workers = cpu_count()

    worker = functools.partial(
        scan_region_file,
        targets=list(targets),
        loose=loose,
        exclude_containers=tuple(exclude_containers),
        exclude_items=tuple(exclude_items),
    )

    all_matches: list[Match] = []

    if workers == 1 or total <= 1:
        for completed, path in enumerate(path_list, start=1):
            all_matches.extend(worker(path))
            if progress is not None:
                progress(completed, total, path)
        return all_matches

    with ProcessPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(worker, path): path for path in path_list}
        for completed, future in enumerate(as_completed(futures), start=1):
            all_matches.extend(future.result())
            if progress is not None:
                progress(completed, total, futures[future])

    return all_matches
