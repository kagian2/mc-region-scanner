# A short NBT & region-file primer

This explains just enough of the Minecraft **Anvil** storage format to
understand what `mc-region-scanner` does. It is not a full spec — for that, see
the [Minecraft Wiki: Region file format](https://minecraft.wiki/w/Region_file_format)
and [NBT format](https://minecraft.wiki/w/NBT_format).

## Where the data lives

A Java-edition world keeps its terrain in a `region/` directory:

```
world/
  level.dat
  region/
    r.0.0.mca
    r.-1.0.mca
    r.0.-1.mca
    ...
  DIM-1/region/   (the Nether)
  DIM1/region/    (the End)
```

Each `r.<regionX>.<regionZ>.mca` file stores a **32 × 32 block of chunks**
(1024 chunks). A chunk is 16 × 16 blocks wide and spans the full world height.

## Region file layout

A region file is a sequence of 4 KiB **sectors**:

```
+----------------------+  sector 0
| location table (4KB) |
+----------------------+  sector 1
| timestamp table (4KB)|
+----------------------+  sector 2
| chunk data ...       |
+----------------------+
```

### Location table (first 4 KiB)

1024 big-endian 32-bit entries, one per chunk slot. Each entry packs two
numbers:

```
 byte 0   byte 1   byte 2   byte 3
[------ offset (sectors) ------][size]
          (high 3 bytes)        (low byte)
```

- **offset** = `entry >> 8` — where the chunk starts, measured in 4 KiB sectors
  from the start of the file. Multiply by 4096 for a byte offset.
- **size** = `entry & 0xFF` — how many sectors the chunk occupies.

An all-zero entry means "this chunk isn't stored". This project implements that
arithmetic in `region_scanner.region.parse_location`.

### Timestamp table (second 4 KiB)

1024 entries of last-modified timestamps. The scanner doesn't need these and
skips straight past them.

### Chunk records

At a chunk's byte offset you find:

```
+--------+-------------+---------------------------+
| length | compression | compressed NBT payload    |
| 4 bytes|   1 byte    | (length - 1) bytes        |
+--------+-------------+---------------------------+
```

- **length** — big-endian; counts the compression byte plus the payload.
- **compression** — `1` = gzip, `2` = zlib/deflate (the common case), `3` =
  uncompressed.

`region_scanner.chunk.decompress_chunk` handles all three.

## NBT (Named Binary Tag)

Once decompressed, a chunk is an **NBT** tree: a recursive structure of named,
typed tags (compounds/maps, lists, ints, strings, byte arrays, …). This project
uses [`nbtlib`](https://pypi.org/project/nbtlib/) to parse it, reading straight
from an in-memory buffer:

```python
import io, nbtlib
nbt_file = nbtlib.File.parse(io.BytesIO(decompressed_bytes), byteorder="big")
```

The outer file wraps everything under a single, usually empty, root name;
`region_scanner.chunk.get_root` unwraps that.

### Finding containers

Containers (chests, barrels, shulker boxes, hoppers, vaults, …) are stored as
**block entities** (historically **tile entities**):

- **Modern (1.18+):** a top-level `block_entities` list on the chunk root.
- **Legacy:** a `TileEntities` list, often nested under a `Level` compound.

`region_scanner.chunk.extract_tile_entities` returns whichever is present. Each
block entity is a compound with at least:

```
id:    "minecraft:chest"     # what kind of block entity
x, y, z: 128, 64, -256       # absolute block coordinates
Items: [ { id: "minecraft:mace", Count: 1, Slot: 0 }, ... ]
```

The scanner recursively collects every `id` string (see
`region_scanner.search.extract_item_ids`) and checks whether any match your
targets. When one does, it records the block entity's `x/y/z` and emits a
`/tp @s x y z` command.

## Why scan offline

The server writes region files continuously while it runs. Reading them live
can catch a file mid-write (a corrupt or partial read). Always scan a **copy**
of the world or stop the server first. This tool only reads, so it will never
damage your world — but a live server can still hand it inconsistent bytes.
