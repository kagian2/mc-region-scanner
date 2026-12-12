# Contributing

Thanks for your interest in improving mc-region-scanner! This is a small
project, so the process is lightweight.

## Getting set up

```bash
python -m pip install -e ".[dev]"
```

That installs the package in editable mode plus the dev tools (`pytest`,
`ruff`, `tqdm`).

## Before you open a pull request

1. **Run the tests:**
   ```bash
   python -m pytest
   ```
2. **Lint:**
   ```bash
   ruff check .
   ```
   Many issues auto-fix with `ruff check . --fix`.
3. **Keep CI green.** The GitHub Actions workflow runs ruff and pytest on
   Windows for Python 3.10 and 3.12.

## Project layout

```
region_scanner/
  region.py     region reader + location-table offset math
  chunk.py      decompression + NBT decode + tile-entity extraction
  search.py     item matching
  models.py     the Match result dataclass
  scanner.py    multiprocessing orchestration
  reporting.py  table / CSV / JSON output
  config.py     JSON config loading
  cli.py        argparse entry point
  gui.py        tkinter/ttk GUI
tests/          pytest suite (+ fixtures.py synthesizes region bytes)
docs/           this guide + the NBT/region primer
```

## Guidelines

- **Type hints and docstrings** on public functions, please — match the style
  already in the modules.
- **Keep the pure functions pure.** Offset math, item matching, and formatting
  live in modules with no multiprocessing or I/O so they stay easy to test.
- **Add tests** for new behaviour. The helpers in `tests/fixtures.py` can build
  valid NBT chunks and whole region files in memory — no real world data
  needed, and none should ever be committed (see `.gitignore`).
- **Never commit world data** (`*.mca`, `level.dat`, etc.).
- **Worker functions must be picklable.** Anything handed to the process pool
  (and anything returned from it) needs to be a module-level function or a
  simple, picklable value.

## Reporting bugs

Open an issue with: your Python version, OS, the command you ran, and the full
error output. If a specific world triggers it, describe the chunk format
(modern vs legacy) rather than attaching world files.
