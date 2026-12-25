# 验证记录

## 环境

- Minecraft 1.21.1
- NeoForge 21.1.268
- Java 21.0.10
- Gradle 9.5.1
- 模组 ID：`testforblocks_legacy`

## 构建

执行 `clean build` 成功。产物：

```text
build/libs/testforblocks-legacy-1.0.0+mc1.21.1.jar
```

## 专用服务器实测

启动 1.21.1 专用服务器后，Mod List 中确认加载：

```text
TestForBlocks Legacy 1.0.0 (testforblocks_legacy)
```

通过 RCON 执行了 60 条命令，`ALL CHECKS PASSED`。实际通过的场景：

| 场景 | 结果 |
| --- | --- |
| 两个区域完全一致（默认 `all`） | 输出 `12 blocks compared` |
| 方块状态不一致 | 报 `Source and destination are not identical` |
| `masked` 下非空气不匹配 | 失败 |
| 源区域空气、目标区域石头 | `masked` 成功，计数为 11；`all` 失败 |
| 源区域空气、目标区域非空气 | `masked` 跳过，成功 |
| 源角落反向、目标区域按同一方向关系匹配 | 成功，计数 2 |
| 反向区域里目标方块顺序不对 | 失败 |
| 负 Y 区域（-3 到 -1） | 成功，计数 4 |
| 楼梯 `facing` 不同/相同 | 分别失败/成功 |
| 箱子内容相同但坐标不同 | 成功；NBT 中的 x/y/z 已忽略 |
| 箱子内容数量不同 | 失败 |
| 524880 方块区域 | 报 `Too many blocks in the specified area (524880 > 524288)` |
| 未加载的远端区域 | 报 `Cannot access blocks outside of the world`，且未加载该区块 |
| 命令方块执行成功 | `SuccessCount: 1`，`LastOutput` 包含成功消息 |
| 命令方块执行失败 | `SuccessCount: 0`，`LastOutput` 包含失败消息 |

复现脚本：`tools/rcon_test.py`。
