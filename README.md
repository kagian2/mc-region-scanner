# mc-region-scanner

Scan Minecraft **Anvil** region files (`.mca`) for specific items and print the
`/tp` coordinates of every container (chest, barrel, shulker box, vault, …)
that holds them. Useful for finding where loot, keys, or rare drops ended up in
a large world without walking every chunk.

It reads region files directly off disk, decompresses each chunk, parses the
NBT, and searches the block/tile entities for your target item IDs. Work is
spread across all CPU cores with a process pool, so even big worlds scan
quickly.

> **Safety first:** run this against an **offline copy** of your world (or a
> backup). Reading region files while the server is live can race with the
> server writing them, giving corrupt reads — and in rare cases stress a world
> that is mid-save. Stop the server or copy the `region/` folder elsewhere
> first. This tool only ever *reads*; it never modifies your world.

## Features

- Point it at any world's `region/` folder and give it any list of items.
- Modern (`block_entities`, 1.18+) **and** legacy (`TileEntities` / `Level`)
  chunk formats.
- Multiprocessing across CPU cores for speed.
- In-memory NBT parsing (no temp files).
- Output as an aligned **table**, **CSV**, or **JSON**, to screen or file.
- Optional JSON **config file** so you don't retype long item lists.
- Progress bar (`tqdm` if installed, otherwise a simple counter).
- A **tkinter GUI** with a sortable results table, copyable `/tp` commands, and
  CSV export.

## Requirements

- Python **3.10+**
- [`nbtlib`](https://pypi.org/project/nbtlib/) `>=2.0,<3` (required)
- [`tqdm`](https://pypi.org/project/tqdm/) (optional, nicer progress bar)
- `tkinter` for the GUI (bundled with the standard python.org Windows/macOS
  installers)

## Installation

```bash
# From the project root
python -m pip install -r requirements.txt

# Or install the package itself (adds the `region-scanner` command)
python -m pip install .
```

## CLI usage

```
region-scanner REGION_DIR --items ITEM [ITEM ...] [options]
```

Run it either as the installed command (`region-scanner`) or as a module
(`python -m region_scanner`).

### Examples

Scan a world for a few items and print a table:

```bash
python -m region_scanner "C:/backups/world/region" --items mace totem_of_undying trial_key
```

Namespaces are optional — `mace` and `minecraft:mace` both match.

Write JSON to a file, using 8 workers:

```bash
python -m region_scanner "C:/backups/world/region" -i enchanted_golden_apple ^
    --workers 8 --output json --output-file loot.json
```

Read the item list from a file (one item per line, `#` comments allowed) and
export CSV:

```bash
python -m region_scanner "C:/backups/world/region" --items-file wanted.txt -o csv -f loot.csv
```

Use a config file (CLI flags still override individual values):

```bash
python -m region_scanner --config example-config.json
```

Exclude noisy containers/items (these filters are **off** by default):

```bash
python -m region_scanner "C:/backups/world/region" -i trial_key ^
    --exclude-container vault --exclude-item ominous_trial_key
```

### Options

| Option | Description |
| --- | --- |
| `REGION_DIR` | World `region/` directory (positional; or set in config). |
| `-i, --items ITEM ...` | Target item names (namespace optional). |
| `--items-file PATH` | Read items from a file, one per line. |
| `-w, --workers N` | Worker processes (default: all cores; `1` = single process). |
| `-c, --config PATH` | JSON config file. |
| `--exclude-container SUBSTR` | Skip containers whose id contains this (repeatable). |
| `--exclude-item ITEM` | Drop this item from matches (repeatable). |
| `--loose` | Substring match over raw NBT (more hits, more false positives). |
| `-o, --output {table,csv,json}` | Output format (default: `table`). |
| `-f, --output-file PATH` | Write output to a file instead of stdout. |
| `--no-progress` | Disable the progress indicator. |
| `--gui` | Launch the graphical interface. |
| `--version` | Print the version. |

### Matching modes

- **Strict (default):** a target matches only a real item/entity `id` value
  (e.g. an `Items` entry with `id: minecraft:mace`). The `minecraft:` namespace
  is optional. This is accurate and avoids false positives.
- **Loose (`--loose`):** the target is matched as a substring of the chunk's
  stringified NBT, like the original script. Catches more edge cases (custom
  data, odd formats) at the cost of occasional false positives.

## GUI usage

```bash
python -m region_scanner --gui
```

Then:

1. **Browse...** to the world's `region/` folder.
2. Type target items (space/comma separated), or pick from the **preset**
   dropdown to add common ones.
3. Choose a **worker** count and optionally tick **Loose match**.
4. Click **Scan**. The progress bar fills as region files complete.
5. Click a column header to **sort**. Select rows and **Copy /tp** (or
   double-click a row) to put the teleport commands on your clipboard.
6. **Export CSV...** to save the full result set.

## How `.mca` region scanning works

See [`docs/nbt-region-primer.md`](docs/nbt-region-primer.md) for the details.
In short:

1. A world's `region/` folder holds `r.<x>.<z>.mca` files, each covering a
   32×32 grid of chunks.
2. The first 4 KiB of a region file is a **location table** of 1024 entries.
   Each entry packs the chunk's offset and length (in 4 KiB sectors).
3. At each offset sits a 4-byte length, a 1-byte compression id, then the
   compressed **NBT** for that chunk.
4. The NBT is decompressed (zlib/gzip) and parsed; its block/tile entities
   (`block_entities` or legacy `TileEntities`) contain containers with `Items`
   lists. The scanner walks those for your target item IDs.

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest        # run the tests
ruff check .            # lint
```

The tests synthesize tiny but valid region/chunk bytes in memory, so they
exercise the real decode path without shipping any world data.

See [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md).

## License

[MIT](LICENSE) © 2026 kagian2
