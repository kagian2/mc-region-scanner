# Changelog

All notable changes to this project are documented here. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.2.0] - 2026-12-14

### Added
- Support for **externally stored (oversized) chunks**: when a chunk is kept in
  a sibling `c.<x>.<z>.mcc` file (flagged with the `0x80` compression bit), the
  scanner now resolves and reads it instead of silently skipping it. Verified
  against a real Minecraft 1.21 world.
- Support for **LZ4-compressed chunks** (compression scheme 4, added in 1.20.5),
  via the `lz4` dependency.

### Fixed
- The compression byte's external-storage flag is now masked off before
  decoding, so flagged chunks are no longer dropped as "unsupported scheme".

## [1.1.0] - 2026-12-13

### Added
- A **persisted user config** auto-created with defaults in the user config
  directory (`%APPDATA%\mc-region-scanner\config.json` on Windows,
  `~/.config/mc-region-scanner/config.json` elsewhere; overridable with the
  `MC_REGION_SCANNER_CONFIG` environment variable). Settings resolve in layers:
  CLI flags > explicit `--config` > persisted config > built-in defaults.
- Every option is now configurable from both the CLI and the config file:
  region/world path, target items, worker count, strict/loose matching,
  excluded containers, excluded items, output format, output file, progress
  toggle, and the `/tp` selector.
- Named item **presets** that can be saved, listed and reused from the CLI
  (`--save-preset`, `--list-presets`, `--preset`) and the GUI.
- New CLI flags: `--preset`, `--tp-selector`, `--progress`, `--save-preset`,
  `--list-presets`, `--save-config`, and `--show-config-path`.
- GUI **Settings tab** that edits every persisted option and includes an item
  preset manager, reading and writing the same config the CLI uses. The window
  now remembers its size and the last-used folder, with cleaner ttk styling and
  one-click "Quick add" item buttons.
- A modern, **DPI-aware GUI** with five switchable colour themes (Light, Dark,
  Nord, Solarized, High Contrast); the picker is in the window header and the
  choice is remembered between runs, with fonts and table rows scaled to the
  monitor.
- `install.bat` one-click Windows installer (installs directly into your Python,
  no virtual environment) and a `RegionScanner.pyw` double-click launcher.
- `tests/test_config.py` covering config defaults, persistence, loading and
  presets; expanded CLI tests for presets, `--save-config` and `--tp-selector`.

### Changed
- `/tp` output everywhere (table, CSV, JSON, GUI) honours the configured
  `tp_selector` instead of a hard-coded `@s`.

## [1.0.0] - 2026-12-12

### Added
- Restructured the original single-file script into the `region_scanner`
  package: `region` (region reader + offset math), `chunk` (decode), `search`
  (item matching), `models` (`Match`), `scanner` (multiprocessing driver),
  `reporting` (table/CSV/JSON), `config` (JSON config), `cli`, and `gui`.
- Configurable region directory and target item list via CLI arguments and an
  optional JSON config file (CLI overrides config).
- `python -m region_scanner` entry point and a `region-scanner` console script.
- Progress reporting with `tqdm` when available, falling back to a plain
  stderr counter.
- Structured output: aligned text table, CSV, and JSON, to stdout or a file.
- tkinter/ttk GUI: folder picker, item entry with presets, worker count, loose
  toggle, background scan with a live progress bar, a sortable results table,
  copyable `/tp` commands, and CSV export.
- `tests/` suite (pytest) covering offset math, decode, item matching,
  reporting, the CLI, and an end-to-end scan over a synthesized in-memory
  region file.
- Packaging: `pyproject.toml`, `requirements.txt`, MIT `LICENSE`, `.gitignore`
  (ignores world data and `*.mca`), and a GitHub Actions CI workflow (ruff +
  pytest on Windows, Python 3.10 and 3.12).
- Documentation: README, an NBT/region primer, and a contributing guide.

### Changed
- NBT is now parsed directly from an in-memory `io.BytesIO` buffer via
  `nbtlib.File.parse`, removing the per-chunk temporary-file round-trip from
  the original script. This is faster and avoids leaking temp files on crash.
- Container and item exclusions (previously the hard-coded `vault` and
  `ominous_trial_key` filters) are now configurable options, off by default.

### Removed
- The original `scan-for-items-based-on-regions.py` script with its hard-coded
  world path and item list. Its behaviour is fully preserved and generalised in
  the package.
