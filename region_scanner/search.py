"""Item matching over NBT tile entities.

Target items are matched against the item IDs found inside a tile entity. By
default matching is *strict*: a target matches only a real item/entity ``id``
value (with the ``minecraft:`` namespace made optional). A *loose* mode falls
back to the original script's substring search over the stringified NBT, which
is more forgiving but can produce false positives.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any


def extract_item_ids(node: Any) -> Iterator[str]:
    """Recursively yield every ``id`` string value within an NBT node.

    Minecraft stores an item's type as an ``id`` tag (e.g. ``minecraft:cookie``)
    inside container ``Items`` lists. Block entities themselves also carry an
    ``id`` (e.g. ``minecraft:chest``); both are yielded here.

    Args:
        node: Any NBT value (compound, list, or leaf).

    Yields:
        Each string found under an ``id`` key, at any depth.
    """
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "id" and isinstance(value, str):
                yield str(value)
            yield from extract_item_ids(value)
    elif isinstance(node, (list, tuple)):
        for element in node:
            yield from extract_item_ids(element)


def normalize_id(item_id: str) -> str:
    """Strip the namespace from an item ID.

    Args:
        item_id: An ID such as ``minecraft:cookie`` or ``cookie``.

    Returns:
        The ID without its ``namespace:`` prefix.
    """
    return item_id.split(":", 1)[-1] if ":" in item_id else item_id


def match_tile_entity(
    tile_entity: Any,
    targets: Iterable[str],
    *,
    loose: bool = False,
) -> list[str]:
    """Return the sorted target items present in a tile entity.

    Args:
        tile_entity: A tile-entity compound.
        targets: Target item names (namespace optional).
        loose: When ``True``, match targets as substrings of the stringified
            tile entity instead of against real ``id`` values.

    Returns:
        The matching targets, sorted and de-duplicated. Empty if none match.
    """
    target_set = {normalize_id(t) for t in targets}
    if not target_set:
        return []

    if loose:
        blob = str(tile_entity)
        return sorted(t for t in target_set if t in blob)

    present = {normalize_id(found) for found in extract_item_ids(tile_entity)}
    return sorted(target_set & present)
