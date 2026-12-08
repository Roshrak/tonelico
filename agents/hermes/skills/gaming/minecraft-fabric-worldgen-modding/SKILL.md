---
name: minecraft-fabric-worldgen-modding
description: "Use when developing Fabric worldgen or Cubiomes mods."
version: 0.1.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [minecraft, fabric, cubiomes, worldgen, ffm, antixray, nbt, mca]
---

# Minecraft Fabric Worldgen & Cubiomes Modding

Workflow and FFM/worldgen invariants for client-side Minecraft Fabric mods that analyze terrain, replay Mojang ore/feature placement, or invoke native `cubiomes` libraries via Java FFM (`com.github.cubiomes`).

## When to Use
- Writing, auditing, or fixing Fabric worldgen, seed-analysis, ore-replay, or structure-prediction mods across Overworld, Nether, and End.
- Calling native `libcubiomes` functions through Java Foreign Function & Memory (FFM) bindings.
- Validating predictions against real generated `.mca` region files or captured chunk dumps.

## Procedure

### 1. Verify Target Client & Native ABI Signatures First
1. Inspect exact method/field signatures in the installed Minecraft client jar and processed Fabric mod jars using `javap -cp ... <Class>` before writing hooks, GUI screens, or block-state readers; never guess Yarn/pre-1.21 names (e.g., unobfuscated modern clients use `Screen.extractRenderState`, `Minecraft.gui.screen()`, `InputConstants.Type.KEYBOARD`).
2. On Minecraft `26.3+`, `InputConstants` migrated from GLFW key numbers to SDL3 scancodes (`InputConstants.KEY_RSHIFT = 229`, not `GLFW.GLFW_KEY_RIGHT_SHIFT = 344`). Always pass `InputConstants.KEY_*` constants to `KeyMapping` rather than `org.lwjgl.glfw.GLFW` constants (GLFW values render raw `key.keyboard.344` in Controls and never trigger), and keep `en_us.json` translation keys aligned (`key.category.<modid>.<id>`, `key.<modid>.<name>`).
3. Whenever a native `Cubiomes` FFM call accepts an opaque `MemorySegment`, verify the expected C struct and buffer contract in the bundled `.so` via `objdump -d` instead of inferring from generated Java bindings.
- **Completion criterion:** Every referenced Minecraft/Fabric/Cubiomes symbol and struct offset is confirmed from bytecode or disassembly.

### 2. Enforce Cubiomes FFM Native Memory & Coordinate Invariants
1. **Pass `Base3dNoise*` to Nether density/fossil calls:** `Cubiomes.sampleNetherFinalDensity`, `sampleNetherNoiseColumn`, and `isViableNetherFossilTerrain` take `TerrainNoise.base3dNoise(terrain)`, not the outer `TerrainNoise*` pointer. Passing `TerrainNoise*` passes `Generator` memory where `Base3dNoise` belongs and `SIGSEGV`-crashes inside `samplePerlin`.
2. **Allocate inclusive column buffers:** `Cubiomes.sampleNoiseColumn(terrain, x, z, minCellY, maxCellY, buf)` writes `maxCellY - minCellY + 1` doubles inclusive (e.g., `57` elements for `[-8..48]`); allocate `>= 64` (strictly `>= maxCellY - minCellY + 1`) doubles to prevent native heap overruns.
3. **Match `[x * H + z]` and `topSolidY + 1` surface indexing:** `Cubiomes.generateRegion(..., cw, ch, ..., heights, 1)` indexes `(x - cx*16) * (ch * 16) + (z - cz*16)` and outputs `topSolidY + 1`. Because `LevelChunk.getHeight(MOTION_BLOCKING_NO_LEAVES, x, z)` subtracts 1 from `Heightmap.getFirstAvailable` to return `topSolidY`, check `natural(blockAt(x, y, z))` before emitting `y + 1` as the surface sample.
4. **Guard `Cubiomes.biome2str` against `NULL` pointers:** Check `ptr != null && ptr.address() != 0` before calling `.getString(0)` when iterating numeric biome IDs (for example to precompute `BitSet` filters); unused biome IDs return `NULL` and crash JVM FFM with `SIGSEGV` in `Unsafe.getLongUnaligned`.
5. **Load native Cubiomes libraries cross-platform (`os.name` + `os.arch`):** Trigger dependency initialization first (`Class.forName("dev.xpple.seedmapper.SeedMapper")` when present) and check `SymbolLookup.loaderLookup().find("str2mc").isEmpty()` before extracting so a dependency's loaded native library is reused once instead of double-loading a second temp DLL on Windows; otherwise branch on OS and architecture (`cubiomes_x86.dll`/`cubiomes_arm.dll` with `.dll` suffix on Windows, `libcubiomes.dylib`/`.dylib` on macOS, `libcubiomes_x86.so`/`libcubiomes_arm.so`/`.so` on Linux) rather than hardcoding `.so`.
- **Completion criterion:** Native FFM probes execute across Overworld, Nether, and End snapshots with zero `hs_err` / `SIGSEGV` crashes, zero surface coordinate offsets, and full Windows/macOS/Linux native compatibility.

### 3. Build Grounded Ore & Structure Replay Without False-Positive Fallbacks
1. **Never fall back to ungrounded `Cubiomes.generateOres`:** On missing terrain volumes or unsupported versions, omit ungrounded predictions rather than spraying seed-only ore blobs into air and caves.
2. **Replay exact Mojang placement over 3x3 host volumes:** Generate ore-rule tables from official reference data (feature order, target predicates, discard chance on air exposure, ore-vein noise) and invalidate cached chunk predictions via a `3x3` neighbor-presence bitmask on `ClientChunkEvents.CHUNK_LOAD` / `CHUNK_UNLOAD`.
3. **Isolate dimension constraints & era checks:** Keep dimension version locks explicit (e.g., single-version Nether replay when rules target one release) and prevent post-1.20 native biomes (`cherry_grove`, etc.) from triggering false upgraded `expanded` lower-layer alerts.
4. **Compensate for Paper Anti-Xray Mode 2:** Detect anomalous isolated unexposed filler counts (`obsidian`, `mossy_cobblestone`, `clay`, `crying_obsidian`, `gilded_blackstone`) and map unexposed interior fillers back to the dimension's expected host rock (`stone`/`deepslate`/`netherrack`) during replay without obscuring exposed ores.
5. **Preserve server-safe defaults:** Keep ore/X-ray overlays disabled by default and gated per normalized server key.
- **Completion criterion:** Overworld/Nether/End replay and search code compiles cleanly with no legacy `generateOres` path and clean dimension isolation.

### 4. Eliminate Client-Thread Stutter & Redundant Native Work
1. **Deduplicate modern `1.18.2+` terrain noise:** `setupTerrainNoise` branches at `mc > MC_1_17` (`0x15`); all `1.18.2+` versions produce bit-identical `generateRegion` heights and `sampleNoiseColumn` density columns. Memoize shared modern heights and noise columns per chunk while still evaluating per-version `getBiomeAt`, reuse `ThreadLocal` `TerrainNoise` and FFM scratch buffers (`Arena.ofAuto()`), and fast-path locked-version detection (`detectForVersion`) instead of scanning all versions.
2. **Preserve `RandomSource` state when pruning neighbor veins:** Only skip out-of-reach neighbor chunk veins after advancing any shared RNG draws (`scattered` / `spheres` when `discard == 0 || discard >= 1`); skipping before `RandomSource` calls desynchronizes subsequent attempts in the same feature.
3. **Cache rules, volumes, and overlay geometry off the render frame:** Precompile rule `BitSet` biome filters once per version, pack `(x, y, z)` into primitive `long`s instead of allocating `Pos` objects inside inner loops, iterate chunk captures in `(ly, z, x)` order matching `PalettedContainer` memory layout while hoisting section/row offsets and reusing a single `BlockPos.MutableBlockPos`, cache captured `Volume`s by `(cx, cz)` via `CHUNK_LOAD`/`CHUNK_UNLOAD` using byte-ID bitmasks (`NATURAL_IDS[256]`) and `IdentityHashMap<BlockState, ...>` (fast-pathing `state.isSolidRender()` before caching empty collision shapes), budget synchronous captures to `1` uncached volume per tick before dispatching to low-priority daemon workers, pre-bake flat `float[]` wireframe buffers plus per-box half-diagonal `radii[]` and packed `rgb[]` bytes so `END_EXTRACTION`/`BEFORE_GIZMOS` allocate zero objects per frame and cull behind-camera boxes via `Camera.forwardVector()` (`dot(center - cam, forward) + radius < 0`), throttle non-adjacent block-state dismissal polling by distance while keeping `ClientPlayerBlockBreakEvents.AFTER` and player AABB intersection checks instant, and keep diagnostic GZIP disk logging disabled by default.
- **Completion criterion:** Per-chunk inference runs in milliseconds without frame drops, tick spikes, or render-loop heap churn.

### 5. Validate Precision & Recall Against Real Worlds
1. Exercise every modified dimension against real generated chunks (`.mca` region worlds or captured chunk exports) and real anti-xray dumps—synthetic terrain stubs miss cave discards, heightmap bugs, and native struct crashes. When a user only points out a bug from a screenshot or asks for a fix, verify with headless unit tests rather than spawning an unsolicited live GUI game window on their desktop.
2. When packaging a distributable build for another user/OS (especially Windows), bundle all hard mod dependencies declared in `fabric.mod.json` (e.g. `seedmapper-2.36.0.jar`, which supplies `cubiomes_x86.dll`) alongside the built `.jar` and a concise install note in a zip archive rather than sending the standalone `.jar` alone.
3. See `references/cubiomes-and-mca-abi.md` for `objdump`/`javap` inspection commands, Cubiomes End/Nether call recipes, and direct `.mca` `block_states` NBT decoding rules (`StringTag` vs `CompoundTag` palette entries and non-spanning packed longs).
- **Completion criterion:** Real-chunk verification achieves high precision without false `expanded` flags or native crashes, and the full test/build script passes.
