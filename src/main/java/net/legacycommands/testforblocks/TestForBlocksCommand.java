package net.legacycommands.testforblocks;

import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import com.mojang.brigadier.exceptions.Dynamic2CommandExceptionType;
import com.mojang.brigadier.exceptions.SimpleCommandExceptionType;
import java.util.List;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.SharedSuggestionProvider;
import net.minecraft.commands.arguments.coordinates.Coordinates;
import net.minecraft.commands.arguments.coordinates.Vec3Argument;
import net.minecraft.core.BlockPos;
import net.minecraft.core.SectionPos;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerChunkCache;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.structure.BoundingBox;
import net.minecraft.world.phys.Vec3;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

/**
 * Restores the Java Edition {@code /testforblocks} command that was removed in 1.13.
 *
 * <p>The comparison rules intentionally follow the original 1.12.2 implementation:</p>
 * <ul>
 *   <li>source and destination are the same shape, and the destination keeps the orientation implied by the two source corners;</li>
 *   <li>{@code all} compares every block state, while {@code masked} skips air in the source region;</li>
 *   <li>block entities must have identical full NBT once their {@code x}, {@code y} and {@code z} tags are removed;</li>
 *   <li>the source region may contain at most 524288 blocks;</li>
 *   <li>the command result (and therefore the comparator output of a command block) is the number of matching blocks.</li>
 * </ul>
 */
public final class TestForBlocksCommand {
    public static final int MAX_BLOCKS = 524288;

    private static final int PERMISSION_LEVEL = 2;
    private static final List<String> MODES = List.of("all", "masked");

    private static final SimpleCommandExceptionType ERROR_OUT_OF_WORLD = new SimpleCommandExceptionType(
        Component.translatableWithFallback(
            "commands.compare.outOfWorld",
            "Cannot access blocks outside of the world"
        )
    );
    private static final SimpleCommandExceptionType ERROR_FAILED = new SimpleCommandExceptionType(
        Component.translatableWithFallback(
            "commands.compare.failed",
            "Source and destination are not identical"
        )
    );
    private static final Dynamic2CommandExceptionType ERROR_TOO_MANY_BLOCKS = new Dynamic2CommandExceptionType(
        (count, maximum) -> Component.translatableWithFallback(
            "commands.compare.tooManyBlocks",
            "Too many blocks in the specified area (%s > %s)",
            count,
            maximum
        )
    );

    private TestForBlocksCommand() {
    }

    public static void register(RegisterCommandsEvent event) {
        event.getDispatcher().register(
            Commands.literal("testforblocks")
                .requires(source -> source.hasPermission(PERMISSION_LEVEL))
                .then(
                    Commands.argument("begin", Vec3Argument.vec3(false))
                        .then(
                            Commands.argument("end", Vec3Argument.vec3(false))
                                .then(
                                    Commands.argument("destination", Vec3Argument.vec3(false))
                                        .executes(context -> execute(context, false))
                                        .then(
                                            Commands.argument("mode", StringArgumentType.word())
                                                .suggests((context, builder) -> SharedSuggestionProvider.suggest(MODES, builder))
                                                .executes(
                                                    context -> execute(
                                                        context,
                                                        "masked".equals(StringArgumentType.getString(context, "mode"))
                                                    )
                                                )
                                        )
                                )
                        )
                )
        );
    }

    private static int execute(CommandContext<CommandSourceStack> context, boolean masked)
        throws CommandSyntaxException {
        CommandSourceStack source = context.getSource();
        ServerLevel level = source.getLevel();

        BlockPos begin = resolveBlockPos(context, "begin");
        BlockPos end = resolveBlockPos(context, "end");
        BlockPos destination = resolveBlockPos(context, "destination");

        BoundingBox sourceBox = BoundingBox.fromCorners(begin, end);
        BlockPos extent = end.subtract(begin);
        BlockPos destinationEnd = destination.offset(extent);
        BoundingBox destinationBox = BoundingBox.fromCorners(destination, destinationEnd);

        long volume = (long) sourceBox.getXSpan() * sourceBox.getYSpan() * sourceBox.getZSpan();
        if (volume > MAX_BLOCKS) {
            throw ERROR_TOO_MANY_BLOCKS.create(volume, (long) MAX_BLOCKS);
        }

        if (!isRegionLoaded(level, sourceBox) || !isRegionLoaded(level, destinationBox)) {
            throw ERROR_OUT_OF_WORLD.create();
        }

        long matched = 0;
        BlockPos.MutableBlockPos sourcePos = new BlockPos.MutableBlockPos();

        for (int z = sourceBox.minZ(); z <= sourceBox.maxZ(); z++) {
            for (int y = sourceBox.minY(); y <= sourceBox.maxY(); y++) {
                for (int x = sourceBox.minX(); x <= sourceBox.maxX(); x++) {
                    sourcePos.set(x, y, z);

                    BlockState sourceState = level.getBlockState(sourcePos);
                    if (masked && sourceState.is(Blocks.AIR)) {
                        continue;
                    }

                    // Preserve the orientation of the source selection: the destination starts at
                    // "destination" for the "begin" corner and ends at destination + (end - begin).
                    BlockPos destinationPos = destination.offset(
                        x - begin.getX(),
                        y - begin.getY(),
                        z - begin.getZ()
                    );

                    if (!sourceState.equals(level.getBlockState(destinationPos))) {
                        throw ERROR_FAILED.create();
                    }

                    BlockEntity sourceBlockEntity = level.getBlockEntity(sourcePos);
                    if (sourceBlockEntity != null) {
                        BlockEntity destinationBlockEntity = level.getBlockEntity(destinationPos);
                        if (destinationBlockEntity == null) {
                            throw ERROR_FAILED.create();
                        }

                        CompoundTag sourceTag = sourceBlockEntity.saveWithFullMetadata(level.registryAccess());
                        CompoundTag destinationTag = destinationBlockEntity.saveWithFullMetadata(level.registryAccess());
                        sourceTag.remove("x");
                        sourceTag.remove("y");
                        sourceTag.remove("z");
                        destinationTag.remove("x");
                        destinationTag.remove("y");
                        destinationTag.remove("z");

                        if (!sourceTag.equals(destinationTag)) {
                            throw ERROR_FAILED.create();
                        }
                    }

                    matched++;
                }
            }
        }

        int result = (int) matched;
        source.sendSuccess(
            () -> Component.translatableWithFallback(
                "commands.compare.success",
                "%s blocks compared",
                result
            ),
            true
        );
        return result;
    }

    private static BlockPos resolveBlockPos(CommandContext<CommandSourceStack> context, String name) {
        Coordinates coordinates = Vec3Argument.getCoordinates(context, name);
        Vec3 position = coordinates.getPosition(context.getSource());
        return BlockPos.containing(position);
    }

    private static boolean isRegionLoaded(ServerLevel level, BoundingBox box) {
        BlockPos min = new BlockPos(box.minX(), box.minY(), box.minZ());
        BlockPos max = new BlockPos(box.maxX(), box.maxY(), box.maxZ());
        if (!level.isInWorldBounds(min) || !level.isInWorldBounds(max)) {
            return false;
        }

        ServerChunkCache chunkSource = level.getChunkSource();
        int minChunkX = SectionPos.blockToSectionCoord(box.minX());
        int maxChunkX = SectionPos.blockToSectionCoord(box.maxX());
        int minChunkZ = SectionPos.blockToSectionCoord(box.minZ());
        int maxChunkZ = SectionPos.blockToSectionCoord(box.maxZ());

        for (int chunkX = minChunkX; chunkX <= maxChunkX; chunkX++) {
            for (int chunkZ = minChunkZ; chunkZ <= maxChunkZ; chunkZ++) {
                if (!chunkSource.hasChunk(chunkX, chunkZ)) {
                    return false;
                }
            }
        }

        return true;
    }
}
