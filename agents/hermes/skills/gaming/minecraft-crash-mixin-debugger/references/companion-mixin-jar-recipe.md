# Companion Fabric Mixin Jar Recipe (Unobfuscated MC 26.3+)

## 1. Direct JDK 25 `javac` + `jar` Build (No Loom / No Refmap)
Unobfuscated MC `26.3+` client jars and Fabric mods use Mojang names directly. Compile against PrismLauncher's `libraries/` and the instance's `mods/` jars:

```bash
CP_LIST=(
  "$LIBS/com/mojang/minecraft/26.3/minecraft-26.3-client.jar"
  "$LIBS/net/fabricmc/fabric-loader/0.19.5/fabric-loader-0.19.5.jar"
  "$LIBS/net/fabricmc/sponge-mixin/0.17.4+mixin.0.8.7/sponge-mixin-0.17.4+mixin.0.8.7.jar"
  "$LIBS/it/unimi/dsi/fastutil/8.5.18/fastutil-8.5.18.jar"
  "$LIBS/com/google/guava/guava/33.6.0-jre/guava-33.6.0-jre.jar"
  "$LIBS/com/google/guava/failureaccess/1.0.3/failureaccess-1.0.3.jar"
  "$LIBS/com/google/code/gson/gson/2.14.0/gson-2.14.0.jar"
  "$LIBS/org/apache/commons/commons-lang3/3.20.0/commons-lang3-3.20.0.jar"
  "$LIBS/org/apache/logging/log4j/log4j-api/2.26.0/log4j-api-2.26.0.jar"
  "$LIBS/org/apache/logging/log4j/log4j-core/2.26.0/log4j-core-2.26.0.jar"
  "$LIBS/org/apache/logging/log4j/log4j-slf4j2-impl/2.26.0/log4j-slf4j2-impl-2.26.0.jar"
  "$LIBS/com/mojang/logging/1.7.12/logging-1.7.12.jar"
  "$LIBS/org/slf4j/slf4j-api/2.0.17/slf4j-api-2.0.17.jar"
  "$LIBS/org/ow2/asm/asm/9.10.1/asm-9.10.1.jar"
  "$LIBS/org/ow2/asm/asm-tree/9.10.1/asm-tree-9.10.1.jar"
  "$LIBS/com/mojang/datafixerupper/10.0.21/datafixerupper-10.0.21.jar"
  "$LIBS/com/mojang/brigadier/1.3.11/brigadier-1.3.11.jar"
  "$LIBS/org/joml/joml/1.10.9/joml-1.10.9.jar"
  # Plus target mod jars + dependencies from "$MCDIR/mods/"
)
javac --release 25 -encoding UTF-8 -Xlint:unchecked -cp "$(IFS=:; echo "${CP_LIST[*]}")" -d build/classes "${MAIN_SRCS[@]}"
cp -r src/main/resources/* build/classes/
jar cf build/<modid>-1.0.0+mc26.3.jar -C build/classes .
```

Notes:
- Include `brigadier` when compiling against `net.minecraft.network.chat.Component` (`Component` extends `com.mojang.brigadier.Message`).
- Include `com.mojang.logging`, `failureaccess`, `log4j-core`, and `log4j-slf4j2-impl` when running standalone JVM tests that instantiate Minecraft `CompoundTag` / `NbtIo`.
- Set `@Mixin(value = TargetClass.class, remap = false)` and `"compatibilityLevel": "JAVA_25"` in `<modid>.mixins.json`.
- Gate optional target mods via `"plugin": "<pkg>.<Plugin>"` implementing `IMixinConfigPlugin` and checking `FabricLoader.getInstance().isModLoaded("<modid>")`.

## 2. Automated ASM Mixin Bytecode Verification
Before dropping the jar into `mods/`, parse both the built jar's Mixin `.class` files and the target mod `.jar` files with ASM `ClassReader` + `ClassNode`:
1. Resolve `@Mixin(value = ...)` internal class name on each Mixin class.
2. Collect `name + desc` for every method and `name + ":" + desc` for every field on the target `ClassNode`.
3. Assert every `@Inject(method = ...)` string matches a target `name + desc` verbatim.
4. Assert every `@Shadow` field matches a target `name + ":" + desc` and every `@Shadow` method matches a target `name + desc`.
5. Parse `fabric.mod.json` and `*.mixins.json` and assert every declared entrypoint, plugin, and mixin `.class` entry exists in the jar.
6. Grep all other jars in `mods/` for the target class names to catch third-party Mixin overlaps early.

## 3. Streaming NBT & Sparse Voxel Patterns
- **`GZIPInputStream` exact skipping:** `InputStream.skip(n)` frequently returns fewer than `n` bytes on compressed streams. Loop `long s = in.skip(rem);` and fall back to `in.read()` when `s <= 0` (throwing `EOFException` on `-1`).
- **Hash-ordered root NBT compounds:** Vanilla `CompoundTag` serializes keys in hash order, so `blocks` can appear at byte 36 before `palette`, `author`, and `DataVersion`. Use Pass 1 (parse small header keys, skip `blocks` payload while recording `count`, early-exit only if all metadata fields are already seen, cache metadata by `(path, size, mtime)`) and Pass 2 (stream `blocks` directly into primitive storage).
- **MaLiLib & Minecraft NBT interop:** Use `CompoundData.read(DataInput, depth, new SizeTracker(SizeTracker.FILE_MAX_BYTES))` to read small sub-compounds (`palette` entries, block entity `nbt`, `entities`) cleanly without hand-rolling NBT parsers; use `CompoundTag.write(DataOutput)` when streaming palette compounds out.
- **GZIP inside `ZipOutputStream`:** Do not wrap `GZIPOutputStream(zos)` in `try-with-resources`; finish with `dataOut.flush(); gzip.finish(); bos.flush();` so the enclosing `ZipOutputStream` stays open for `zos.closeEntry()`.
- **Sparse `16x16x16` subchunk layout:** Store empty subchunks as `null`, sparse subchunks (`<= 512` non-air blocks) in a power-of-2 open-addressed `int[]` with backward-shift deletion (no tombstones; e.g. `((localIdx + 1) << 19) | paletteId`), and auto-promote dense subchunks to `short[4096]` (or `int[4096]` when `id > 65535`). Fall back from flat `Object[]` to `Long2ObjectOpenHashMap<Object>` when section count exceeds `4,194,304`.
