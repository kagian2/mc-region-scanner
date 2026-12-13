"""Result data model."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Match:
    """A single container holding one or more target items.

    The class is frozen (hashable) and uses only picklable field types so it
    can cross process boundaries when returned by worker processes.

    Attributes:
        x: Block X coordinate of the container.
        y: Block Y coordinate of the container.
        z: Block Z coordinate of the container.
        container_id: The tile-entity ID, e.g. ``minecraft:chest``.
        items: The matched target item names found inside.
        region_file: The name of the region file the match came from.
    """

    x: int
    y: int
    z: int
    container_id: str
    items: tuple[str, ...] = field(default_factory=tuple)
    region_file: str = ""

    def tp_command(self, selector: str = "@s") -> str:
        """Return a Minecraft ``/tp`` command to this container.

        Args:
            selector: The target selector, e.g. ``@s`` or a player name.

        Returns:
            A ready-to-paste ``/tp`` command string.
        """
        return f"/tp {selector} {self.x} {self.y} {self.z}"

    def to_dict(self, selector: str = "@s") -> dict[str, object]:
        """Return a JSON/CSV-friendly dictionary representation.

        Args:
            selector: The ``/tp`` target selector used for ``tp_command``.
        """
        return {
            "x": self.x,
            "y": self.y,
            "z": self.z,
            "container_id": self.container_id,
            "items": list(self.items),
            "region_file": self.region_file,
            "tp_command": self.tp_command(selector),
        }
