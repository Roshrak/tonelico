# Cubiomes FFM & Anvil `.mca` Verification Reference

## 1. Inspecting Native `libcubiomes` Struct Contracts
Generated Java FFM wrappers type every C struct pointer as `MemorySegment`. When a downcall crashes (`SIGSEGV`) or reads garbage:
1. Extract the shared library from the dependency jar into a scratch directory.
2. Disassemble the target symbol and its initializer (`initTerrainNoise`, `sampleNetherFinalDensity`, `sampleNetherNoiseColumn`, `sampleFinalDensity`):
   - Check the first pointer argument passed to child calls (`%rdi` on x86-64 SysV ABI).
   - For example, `initTerrainNoise(TerrainNoise*, seed, dim)` calls `applySeed(tn, dim, seed)` at offset `0` (`Generator g`), then `initBlendedNoise(tn + 0x6030, seed, dim)` (`TerrainNoise.base3dNoise(tn)`), and exits early for Nether (`dim == -1`). `sampleNetherFinalDensity` immediately passes `%rdi` straight to `sampleBase3dNoise`, proving it requires `TerrainNoise.base3dNoise(tn)` rather than `tn`.
   - Check loop bounds on column writers (`sampleNetherNoiseColumn` / `sampleNoiseColumn`) to verify inclusive `[minCellY..maxCellY]` write counts against the Java `arena.allocate(...)` length.
   - Inspect `setupTerrainNoise` branch thresholds (`cmp $0x15, %ebp` = `MC_1_17`) to confirm which versions share identical spline/3D terrain noise so `generateRegion` and `sampleNoiseColumn` can be safely memoized across `1.18.2+` while keeping `getBiomeAt` per-version.
   - Guard string-returning helpers like `Cubiomes.biome2str(vc, id)` with `ptr != null && ptr.address() != 0` before `.getString(0)`.

## 2. Dimension-Specific Cubiomes Patterns
- **Overworld (`dim = 0`)**: `TerrainNoise` + `initTerrainNoise(terrain, seed, 0)`, `sampleNoiseColumn(terrain, x, z, -8, 48, buf)` (allocate `>= 64` doubles), `generateRegion(terrain, cx, cz, cw, ch, NULL, 0, 48, heights, 1)`.
- **Nether (`dim = -1`)**: `TerrainNoise` + `initTerrainNoise(terrain, seed, -1)`, pass **`TerrainNoise.base3dNoise(terrain)`** to `sampleNetherFinalDensity` and `isViableNetherFossilTerrain`. Use `getStructurePos` + `isViableStructurePos` + `getVariant` for Fortress, Bastion, and Nether Fossil searches.
- **End (`dim = 1`)**:
  - `Generator` + `applySeed(g, 1, seed)` + `SurfaceNoise` + `initSurfaceNoise(sn, 1, seed)`.
  - End City / Elytra Ship detection: check `getStructurePos(End_City, ...)` -> `isViableStructurePos` -> `isViableEndCityTerrain(g, sn, sx, sz)` -> `getEndCityPieces(pieces, seed, sx >> 4, sz >> 4)` and offset piece `bb0`/`bb1` Y coordinates by `endCityBaseY` (minimum corner height across `[0, 5]` via `getEndSurfaceHeight`). Pieces whose name contains `"ship"` hold the Elytra.
  - Return Gateways (`end_gateway`): replay vanilla `WorldgenRandom(XoroshiroRandomSource(0))` `setDecorationSeed` + `setFeatureSeed(..., 0, 4)` + `nextInt(700) == 0`, checking `end_highlands` biome and `getEndSurfaceHeight > 0`.

## 3. Decoding Modern Anvil `.mca` Chunks Directly for Ground-Truth Tests
When reading Minecraft `1.18+` / `26.x` `.mca` region files via `net.minecraft.nbt.NbtIo`:
- **Region sector table:** First `4096` bytes contain `1024` big-endian entries (`offset = (b0<<16)|(b1<<8)|b2` in 4KB sectors). Each chunk payload starts with 4-byte big-endian length and 1-byte compression type (`2` = zlib `InflaterInputStream`, `1` = gzip `GZIPInputStream`).
- **Palette entry types (`sections[].block_states.palette`):** Entries with block properties are `CompoundTag` (`tag.getString("Name")`), whereas propertyless blocks in newer `.mca` versions may be stored directly as `StringTag` (`tag.asString()`). Handle both or all simple blocks parse as air/missing!
- **Uniform single-block sections:** When all 4096 blocks share `palette[0]`, `block_states.data` (`long[]`) is absent/empty (`data.length == 0`) — fill all 4096 positions with `palette[0]` instead of skipping the section.
- **Non-spanning packed longs:** `bitsPerEntry = max(4, 32 - Integer.numberOfLeadingZeros(max(1, palette.size() - 1)))`, `perLong = 64 / bitsPerEntry`, index `i = ly * 256 + lz * 16 + lx` maps to `longIdx = i / perLong`, shift `(i % perLong) * bitsPerEntry`.
