---
name: minecraft-crash-mixin-debugger
description: "Use when debugging MC crashes/OOMs or writing Mixin fixes."
version: 1.1.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [minecraft, crash, mixin, fabric, debugging, optimization]
---

# Minecraft Crash Report, Bytecode Audit & Companion Mixin Patching

Workflow for diagnosing Minecraft Fabric crashes, `OutOfMemoryError`s, Mixin conflicts, and client freezes, and delivering clean drop-in companion Fabric Mixin fix/optimization jars when a mod itself is the bottleneck.

## When to Use
- Diagnosing why a PrismLauncher Minecraft instance failed to launch, crashed mid-game, froze, or threw a Fabric/Sodium/Iris Mixin error or `OutOfMemoryError`.
- Fixing or optimizing a crashing third-party Fabric mod (e.g. Litematica, Mapart Helper) when updating/disabling is not enough.

## Tools & MCP Integration
- `mcp_minecraft_ops_mcp_mc_crash_log_analyzer`: Scans `latest.log` or crash reports for Java exceptions and Mixin failures.
- `mcp_minecraft_ops_mcp_mc_list_mods_and_packs`: Lists all `.jar` mods in the instance.
- `javap -cp ... -c -p <Class>`: Inspects exact target mod bytecode before designing any Mixin hook.

## Procedure

### 1. Triage the Crash or Bottleneck
1. Run `mc_crash_log_analyzer` (or read `logs/latest.log` and `crash-reports/`) to extract the full `Caused by:` stack trace and offending Mixin target or allocation site.
2. Cross-reference the crashing package against `mc_list_mods_and_packs` to pinpoint the exact mod `.jar`.
3. If the issue is a simple version mismatch or incompatible mod pair, recommend disabling, updating, or replacing the conflicting mod and stop here.

### 2. Audit Target Mod Bytecode Before Writing Any Patch
1. Inspect every target class with `javap -cp "<mod_jar>" -c -p <fqcn>` — never guess method descriptors, private field names, record accessors, or constructor order.
   - **Pitfall (Constructor init order before hooked calls):** Verify in constructor bytecode that `final` dimension/state fields are assigned *before* the helper method you `@Inject` into (e.g. `setBits`), otherwise your `HEAD` hook reads default zeros.
   - **Pitfall (GUI action indirection):** Trace the full caller chain from the GUI button handler down to the crashing method (e.g. `GuiSchematicLoad` -> `WorldUtils.convertStructureToLitematicaSchematic` -> `LitematicaSchematic.createFromFile`) so you hook every entry point that triggers the bottleneck (load, metadata preview, DataVersion probe, material list, chunk rebuild).
2. Inspect target `fabric.mod.json` and `*.mixins.json` for Java version (`JAVA_25`), Mixin `minVersion`, and whether a refmap is used.
3. Scan all other jars in `mods/` for references to your target classes so you do not collide with third-party Mixins.

### 3. Deliver a Drop-In Companion Fabric Mixin Jar (Never Mutate Original Mod Jars)
1. **Never modify original third-party mod `.jar` files.** Build a separate companion Fabric Mixin `.jar` in `mods/` so the user can toggle or remove it cleanly in PrismLauncher without breaking mod updates.
2. On unobfuscated Minecraft `26.3+`, compile directly with the instance's OpenJDK `javac` + `jar` against PrismLauncher `libraries/` and installed `mods/` jars — no Gradle, Loom, or refmap generation is required; set `@Mixin(value = Target.class, remap = false)`.
3. Gate optional target-mod Mixins with an `IMixinConfigPlugin` (`FabricLoader.getInstance().isModLoaded("<modid>")` in `shouldApplyMixin`) so disabling one target mod never crashes client startup.
4. Keep performance-fix containers and streaming I/O safe under real mod workloads:
   - **64-bit / per-axis voxel indexing:** Never compute linear 3D indices in 32-bit `int` (`y * sizeLayer + z * sizeX + x` overflows at `2,147,483,647` voxels); use `long` or subchunk coordinates `(sx, sy, sz)` with lock-free read paths for background daemon worker threads.
   - **Streaming NBT over GZIP:** Never rely on `InputStream.skip(n)` returning `n` on `GZIPInputStream` (use a `skipExact` loop falling back to `read()`), and never assume root NBT compound key order (`CompoundTag` iterates in hash order, so `blocks` can precede `palette`/`author`/`DataVersion` — use a two-pass header-then-blocks stream and cache metadata headers by `(path, size, mtime)`).
   - **GZIP inside ZIP:** Never `close()` a `GZIPOutputStream` wrapping a `ZipOutputStream` (it closes the outer zip stream); call `out.flush(); gzip.finish(); bos.flush();` instead.
   - **Bulk chunk-queue filtering:** When placing or unloading massive multi-thousand-chunk regions with full-load disabled, filter chunk-rebuild/unload loops to currently loaded/present chunks so `LinkedBlockingQueue` removal scans do not freeze the client thread `O(N^2)`.

### 4. Headless Bytecode & Real-Data Verification Gate (Before Installing)
1. Run an automated ASM `ClassReader` self-test against the actual installed target mod `.jar`s that verifies:
   - Every `@Inject(method = ...)` descriptor exists verbatim on its `@Mixin` target class.
   - Every `@Shadow` field (`name:desc`) and `@Shadow` method (`name + desc`) exists verbatim on its target class.
   - Every class declared in `fabric.mod.json` and `*.mixins.json` is present inside the packaged jar.
   - Zero third-party jars in `mods/` have conflicting Mixin targets.
2. Exercise the packaged jar in a strict memory-capped JVM (`-Xmx1024m`) against real failing artifacts (real `.nbt` schematics, `NbtIo.readCompressed` roundtrips, bit-array parity tests) before copying it into `mods/`.

See `references/companion-mixin-jar-recipe.md` for the JDK 25 direct-`javac` classpath recipe, ASM Mixin verifier snippet, and `GZIPInputStream`/`ZipOutputStream` streaming patterns.
