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
- Works with **current Minecraft (1.21+)** and older worlds alike: modern
  (`block_entities`, 1.18+) and legacy (`TileEntities` / `Level`) chunks; every
  Anvil compression scheme (gzip, zlib, uncompressed, and LZ4 from 1.20.5); and
  oversized chunks stored externally as `c.<x>.<z>.mcc` files. Item matching
  keys on the item `id`, which is stable across the 1.20.5 item-format change.
- Multiprocessing across CPU cores for speed.
- In-memory NBT parsing (no temp files).
- Output as an aligned **table**, **CSV**, or **JSON**, to screen or file.
- Fully configurable via a **persisted JSON config** (auto-created with
  defaults) plus CLI flags, with named item **presets** you can save and reuse.
- Progress bar (`tqdm` if installed, otherwise a simple counter).
- A modern, **DPI-aware tkinter GUI** with a Scan tab (sortable results, copyable
  `/tp` commands, CSV export) and a **Settings** tab that edits every option and
  manages presets. Five switchable colour themes (Light, Dark, Nord, Solarized,
  High Contrast) are available from the header and remembered between runs.

## Requirements

- Python **3.10+**
- [`nbtlib`](https://pypi.org/project/nbtlib/) `>=2.0,<3` (required)
- [`tqdm`](https://pypi.org/project/tqdm/) (optional, nicer progress bar)
- `tkinter` for the GUI (bundled with the standard python.org Windows/macOS
  installers)

## Installation

### Windows: one double-click

Double-click **`install.bat`** in the project root. It finds Python and installs
the scanner directly into it (no virtual environment), then prints the next
steps. To open the GUI, double-click **`RegionScanner.pyw`** — no console
window; any startup error is shown in a dialog and saved to
`RegionScanner_error.log`. No terminal knowledge required.

### Manual / other platforms

```bash
# From the project root
python -m pip install -r requirements.txt

# Or install the package itself (adds the `region-scanner` command)
python -m pip install .

# Developers:
python -m pip install -e ".[dev]"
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

Save your current options as the persisted defaults, and save/reuse named item
**presets**:

```bash
# Remember a frequently-used item list as a preset
python -m region_scanner --items mace netherite_ingot elytra --save-preset endgame

# Reuse it later
python -m region_scanner "C:/backups/world/region" --preset endgame

# List presets / persist the resolved options as your defaults
python -m region_scanner --list-presets
python -m region_scanner "C:/backups/world/region" -i mace -w 8 --save-config
```

### Options

| Option | Description |
| --- | --- |
| `REGION_DIR` | World `region/` directory (positional; or set in config). |
| `-i, --items ITEM ...` | Target item names (namespace optional). |
| `--items-file PATH` | Read items from a file, one per line. |
| `--preset NAME` | Use a saved item preset as the target list. |
| `-w, --workers N` | Worker processes (default: all cores; `1` = single process). |
| `-c, --config PATH` | Explicit JSON config file (overrides the persisted config). |
| `--exclude-container SUBSTR` | Skip containers whose id contains this (repeatable). |
| `--exclude-item ITEM` | Drop this item from matches (repeatable). |
| `--loose` | Substring match over raw NBT (more hits, more false positives). |
| `--tp-selector SEL` | Target selector for `/tp` commands (default `@s`). |
| `-o, --output {table,csv,json}` | Output format (default: `table`). |
| `-f, --output-file PATH` | Write output to a file instead of stdout. |
| `--progress` / `--no-progress` | Force the progress indicator on/off. |
| `--save-preset NAME` | Save the resolved item list as a named preset. |
| `--list-presets` | Print saved presets and exit. |
| `--save-config` | Write the resolved options to the persisted user config. |
| `--show-config-path` | Print the persisted config file path and exit. |
| `--gui` | Launch the graphical interface. |
| `--version` | Print the version. |

### Configuration & persistence

Settings resolve in layers, each overriding the one before:

1. **Built-in defaults.**
2. **Persisted user config** — a JSON file auto-created at
   `%APPDATA%\mc-region-scanner\config.json` (Windows) or
   `~/.config/mc-region-scanner/config.json` (elsewhere). This is what the GUI
   Settings tab reads and writes, and where `--save-config`/`--save-preset`
   store values. Run `--show-config-path` to see the exact location, or set the
   `MC_REGION_SCANNER_CONFIG` environment variable to use a custom path.
3. **Explicit `--config FILE`** — see [`example-config.json`](example-config.json).
4. **Individual CLI flags.**

Recognised keys: `region_dir`, `items`, `workers`, `loose`,
`exclude_containers`, `exclude_items`, `output`, `output_file`, `progress`,
`tp_selector`, `presets`, plus the GUI's remembered `window` size and
`last_folder`.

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

The window has two tabs: **Scan** and **Settings**. It uses clean ttk styling
and remembers its size and the last-used folder between runs.

### Scan tab

1. **Browse...** to the world's `region/` folder.
2. Type target items (space/comma separated), use the **Quick add** buttons for
   common items, or pick a saved **preset** from the dropdown.
3. Choose a **worker** count and optionally tick **Loose match**.
4. Click **Scan**. The progress bar fills as region files complete.
5. Click a column header to **sort**. Select rows and **Copy /tp** (or
   double-click a row) to put the teleport commands on your clipboard.
6. **Export CSV...** to save the full result set.

### Settings tab

Edit every persisted option — default region folder, workers, `/tp` selector,
output format and file, excluded containers/items, loose matching and the
progress toggle — then **Save settings** to write them to the same JSON config
the CLI uses (**Reload** re-reads it from disk). The **Item presets** manager
lets you save, delete and reuse named item lists: build one from the current
scan items with **From scan items**, or push a saved preset back into the scan
with **Use in scan**. Saved settings and presets are shared with the CLI
(`--preset`, `--save-config`, etc.).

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
