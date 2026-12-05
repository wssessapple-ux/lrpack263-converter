# lrpack-converter

把 1.20.1 Forge 时代的 LRTactical 内容包（刀、手雷、消耗品那一类）转成新版 TaCZ 能直接加载的样子。

目前支持两个目标：

| 目标 | 平台 | 改什么 |
| --- | --- | --- |
| `neoforge263`（默认） | TaCZ: Renovated 26.3，NeoForge / MC 26.3 | 只改标签 |
| `fabric1211` | TaCZ: Refabricated 1.21.1 + LRTactical Fabric | 改标签 + 重写配方 |

**这个仓库里只有脚本，没有任何模型、贴图、动画、音效或数据文件。** 你要玩哪个包，自己去作者那边下。

## 为什么需要它

老包里的配方材料写的是 Forge 时代的标签：

```json
"item": { "tag": "forge:ingots/netherite" }
```

新版跑在 1.21+ 上，标签命名空间早就换成 `c:` 了，`forge:ingots/netherite` 查不到，表现就是**工作台材料格空着、配方点不动**。

### 26.3（NeoForge）这边改动很小

Renovated 26.3 自带完整的 LRTactical 兼容层，而且作者是照着真实刀包写的兼容：

- 属性 id 自动归一化（`generic.attack_damage` → `minecraft:attack_damage`）
- `recipes/` 旧目录有专门扫描并 merge
- 材料 `{"tag": ...}`、`{"item": ...}` 对象会自动转
- 合成出来的裸刀会自愈补组件（攻击力 / 耐久）
- `MeleeWeaponId` 这个 NBT 键没变

所以**真正必改的只有标签**。

### 1.21.1（Fabric）这边配方必须重写

Fabric 版的 LRTactical 没有上面那套兼容层，它的 codec 直接吃 1.21 原生写法。原包的配方三处都不对：

1. 目录是 `data/<ns>/recipes/`，1.21.1 只读单数 `data/<ns>/recipe/`
2. 材料是对象 `{"tag": "forge:xxx"}`，得改成字符串 `"#c:xxx"`
3. result 的 `item` 是老结构 `{"item": "lrtactical:melee", "nbt": {...}}`，得改成 `{"id": "lrtactical:melee", "components": {"minecraft:custom_data": "{MeleeWeaponId:\"...\"}"}}`

资源层（`assets/` 下的模型、贴图、动画、脚本）和 `index/melee/` 两边格式一模一样，不用动。

## 用法

需要 Python 3.8+，不装任何第三方库。

**Windows 拖拽**（最省事）：把 `.jar` 或 `.zip` 拖到 `run.bat` 上，松手，默认走 NeoForge 26.3。

**命令行：**

```bash
# 默认：Renovated 26.3
python convert.py "DeltaForce Melee Pack-0.2.0.jar"

# Fabric 1.21.1
python convert.py "DeltaForce Melee Pack-0.2.0.jar" -t fabric1211
```

输出默认是输入同目录的 `<包名>-renovated26.3.zip` 或 `<包名>-fabric1211.zip`，也可以自己指定：

```bash
python convert.py "包.jar" -t fabric1211 -o "输出.zip"
```

**已经解包成目录的：**

```bash
python convert.py "包目录" -t fabric1211 -o "输出目录"
```

## 装到哪

两种目标都一样，转换出来的 zip 或目录放进：

```
.minecraft/tacz/
```

**不是 mods。** 老包是 Forge 的 mod jar，直接扔 mods 会被拒绝加载；放进 `tacz/` 它才当内容包读。

服务器同理，放 `<服务端根目录>/tacz/`，然后服务端执行 `/tacz reload`，客户端按 **F3+T**。两边都得装。

### 版本对不上会怎样

刀包依赖 `lrtactical:melee` 这个物品来承载。**26.x 的 Fabric 生态里没有 LRTactical**（Fabric 版只做到 1.21.1），所以：

- 粉丝用 26.3 Fabric → 刀包无论怎么转都用不了，缺物品
- 想用这套刀包 → 只能走 **1.21.1 Fabric**（TaCZ: Refabricated + LRTactical Fabric）

## 它做了什么

- 删掉 `META-INF`（里面是 Forge 的 `mods.toml`，留着只会让人以为要扔 mods）
- 把所有 JSON 里的 `forge:*` 标签改写成 `c:*`，名字变了的单独处理：

| 老标签 | 新标签 |
| --- | --- |
| `forge:leather` | `c:leathers` |
| `forge:glass` | `c:glass_blocks` |
| `forge:gunpowder` | `c:gunpowders` |
| `forge:slimeball` | `c:slime_balls` |
| `forge:glass_panes` | `c:glass_panes` |
| `forge:string` | `c:strings` |
| `forge:blaze_rod` | `c:rods/blaze` |
| `forge:blaze_powder` | `c:dusts/blaze` |

其余 `forge:ingots/*`、`forge:gems/*`、`forge:dyes/*`、`forge:ores/*` 这类直接换成同名 `c:`。

- `-t fabric1211` 时额外做：`recipes/` → `recipe/`、材料对象转字符串、result 转 `id` + `components` 结构，NBT 自动序列化成 SNBT 塞进 `minecraft:custom_data`
- 转换完做一次静态自检：`display/melee/*.json` 里引用的模型、动画、状态机、贴图、槽位图标是否都存在。缺失会直接列出来

## 它不改什么

模型、贴图、动画、Lua 脚本、音效、index 定义，一律不碰。

`neoforge263` 模式不重排 JSON；`fabric1211` 模式因为要改结构，配方文件会被重新序列化（缩进统一为 2 空格）。

如果你的包用了新版本已经删掉的字段，或者动画格式太老，脚本救不了，得手工改。

## 许可，这段重要

- **脚本本身是 MIT**，随便用、随便改。
- **被转换的包还是原作者的。** 这个仓库不包含也不会帮你分发任何资源。
- **不要把转换后的完整包传到 GitHub Release、CurseForge 或任何公开下载点**，除非你拿到了原作者授权。DeltaForce Melee Pack 的许可就是 All Rights Reserved，作者 LesRaisins Studio，公开再分发是侵权。
- TaCZ: Renovated / Refabricated 本体都是 GPL-3.0。如果你改了它们的代码，那部分必须继续 GPL-3.0，不能混进 MIT。

想给朋友用、给自己服务器用，没问题。想公开发布，先去要授权。

## 已知限制

- 只处理标签和配方结构，不处理其他版本差异。
- 不认识的 `forge:` 标签会按「直通改成 `c:`」处理，并在输出里列出来提醒你确认。
- 材料如果带 `nbt`（极少见），1.21.1 上没有等价写法，原样保留并可能失效。
- 自检只看文件在不在，不做格式校验，也不保证实机一定跑得起来。

## 实测过的包

- `[TACZ] DeltaForce Melee Pack 0.2.0`（xjqsh / LesRaisins Studio），11 把刀：
  - `neoforge263`：190 个文件，静态自检全过
  - `fabric1211`：190 个文件，11 个配方全部重写，结构对齐 LRTactical Fabric 官方示例
  - 两边都待实机验证