# TestForBlocks Legacy

为 **Minecraft Java Edition 1.21.1 + NeoForge 21.1.x** 恢复 1.13 中被移除的 `/testforblocks` 命令。

此设计之初是帮助曾经Left2mine的地图创作者在1.21.1Neoforge无法使用testforblocks解决的方案

这个模组只恢复命令本身，不添加物品、方块或其他内容；适合直接放进旧地图、命令方块系统和数据包环境，用来替代原来的
`testforblocks` 逻辑。

## 安装

1. 安装 Minecraft 1.21.1 和 NeoForge 21.1.x。
2. 把 `testforblocks-legacy-1.0.0+mc1.21.1.jar` 放到客户端的 `mods/` 目录，或者专用服务器的 `mods/` 目录。
3. 启动游戏或服务器。

命令完全在服务端执行。**专用服务器只需要服务端安装**；客户端安装模组主要用于中文提示文本，未安装的客户端会显示内置英文回退文本。

## 用法

```text
/testforblocks <x1> <y1> <z1> <x2> <y2> <z2> <x> <y> <z> [all|masked]
```

示例：

```mcfunction
# 比较两个 3×2×2 的区域（默认 all）
testforblocks 10 0 10 12 1 11 30 0 10

# 忽略源区域中的空气
testforblocks 10 0 10 12 1 11 30 0 10 masked

# 源角落顺序反向，目标区域会保持相同的方向关系
testforblocks 12 1 11 10 0 10 30 0 10
```

- 需要权限等级 **2**（OP、命令方块、服务器控制台都可以使用）。
- `mode` 省略时默认为 `all`。
- 为兼容 1.12.2 的宽松解析，第 10 个参数不是 `masked` 时会按 `all` 处理；命令补全只显示 `all` 和 `masked`。

## 与 1.12.2 一致的规则

- 源区域由两个角落决定，顺序可以颠倒；目标区域从 `<x> <y> <z>` 开始，整体形状与源区域相同。
- 目标区域的朝向由 `终点 - 起点` 决定，不会自动镜像。
- `all` 比较区域内每一个方块；`masked` 只跳过源区域中的 `minecraft:air`。
- 除了方块状态，还比较方块实体（箱子、告示牌、命令方块等）的完整 NBT；比较前会去掉 NBT 中的 `x`、`y`、`z` 坐标字段，因此同样内容、不同位置的方块实体可以匹配。
- 如果源位置有方块实体而目标位置没有，比较失败。
- 源区域最多 **524288** 个方块；超出时失败并显示“方块过多”的提示。
- 任意一个区域超出世界范围或所在区块没有加载时失败，不会为了比较而生成新区块。
- 成功时返回匹配/实际比较的方块数量；失败时返回 0 并报错，失败信息与 1.12.2 一致。

## 面向 1.21.1 的必要适配

- 高度范围使用当前世界实际的可建造高度，而不是 1.12.2 固定的 0–255；因此负 Y 区域也可以正常比较。越界仍会报错。
- 坐标使用 1.21.1 的命令坐标参数：支持整数、小数、相对坐标 `~` 以及局部坐标 `^`。相对于玩家或命令方块时，小数相对坐标遵循 1.21.1 的坐标语义。
- all/masked 的“空气”按原版 `Blocks.AIR` 判断；`cave_air`、`void_air` 不属于被忽略的普通空气，这一点与 1.12.2 的 `Blocks.AIR` 判断及 1.21.1 原版 `execute if blocks` 的判断一致。
- 命令返回匹配方块数量，可用于 `/execute store result ... run testforblocks ...`；在命令方块中成功/失败仍表现为比较器的 1/0 输出。

## 构建

需要 JDK 21。工程使用 Gradle Wrapper 和 NeoForge ModDevGradle 2.0.151，开发版本为 NeoForge 21.1.268：

```powershell
.\gradlew.bat build
```

产物位于：

```text
build/libs/testforblocks-legacy-1.0.0+mc1.21.1.jar
```

`build.gradle` 中的 NeoForged 仓库使用 ForgeCDN 镜像；如果当前网络可以直接访问
`maven.neoforged.net`，也可以换回官方仓库。

## 服务端实测

工程带有一个只依赖 Python 标准库的 RCON 端到端测试脚本：

```powershell
python tools\rcon_test.py
```

它需要已经启动的专用服务器，并满足：

```properties
enable-rcon=true
rcon.port=25576
rcon.password=testforblocks
enable-command-block=true
server-port=25577
```

测试覆盖：默认 all、显式 all、masked 对源空气的跳过、非空气不匹配、源/目标角落反向、负 Y、楼梯方块状态、
箱子 NBT、524288 体积上限、未加载区块，以及命令方块中的成功和失败执行。测试脚本会自行把测试用区块加入 forceload，结束后执行
`stop` 关闭测试服务器。

## 目录说明

- `src/main/java`：命令与模组入口。
- `src/main/resources/assets/testforblocks_legacy/lang`：中文/英文提示。
- `tools/rcon_test.py`：服务端行为测试。
- 模组 ID：`testforblocks_legacy`。
