"""mc-region-scanner: scan Minecraft Anvil region files for target items.

This package reads ``.mca`` region files, decompresses their chunks, parses the
NBT payloads and searches block/tile entities (chests, barrels, shulker boxes,
etc.) for a configurable list of item IDs, reporting ``/tp`` coordinates where
matches are found.

The heavy lifting is split into focused modules:

* :mod:`region_scanner.region`    -- Anvil region file reader + offset math.
* :mod:`region_scanner.chunk`     -- chunk decompression + NBT decoding.
* :mod:`region_scanner.search`    -- item matching over NBT tile entities.
* :mod:`region_scanner.models`    -- the :class:`~region_scanner.models.Match` result model.
* :mod:`region_scanner.scanner`   -- multiprocessing orchestration.
* :mod:`region_scanner.reporting` -- table / CSV / JSON output.
* :mod:`region_scanner.config`    -- optional JSON config file loading.
* :mod:`region_scanner.cli`       -- command line entry point.
* :mod:`region_scanner.gui`       -- tkinter GUI.
"""

from __future__ import annotations

from region_scanner.models import Match

__version__ = "1.1.0"

__all__ = ["Match", "__version__"]
