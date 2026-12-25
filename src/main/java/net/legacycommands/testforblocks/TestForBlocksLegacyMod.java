package net.legacycommands.testforblocks;

import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.ModContainer;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;

@Mod(TestForBlocksLegacyMod.MOD_ID)
public final class TestForBlocksLegacyMod {
    public static final String MOD_ID = "testforblocks_legacy";

    public TestForBlocksLegacyMod(IEventBus modBus, ModContainer container) {
        NeoForge.EVENT_BUS.addListener(TestForBlocksCommand::register);
    }
}
