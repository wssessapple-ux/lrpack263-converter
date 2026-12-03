# lrpack263-converter

把 1.20.1 Forge 时代的 LRTactical 内容包（刀、手雷、消耗品那一类）转成 **TaCZ: Renovated 26.3**（NeoForge / MC 26.3）能直接加载的样子。

**这个仓库里只有脚本，没有任何模型、贴图、动画、音效或数据文件。** 你要玩哪个包，自己去作者那边下。

## 为什么需要它

老包里的配方材料写的是 Forge 时代的标签：

```json
"item": { "tag": "forge:ingots/netherite" }
```

26.3 跑在 NeoForge 1.21+ 上，标签命名空间早就换成 `c:` 了，`forge:ingots/netherite` 查不到，表现就是**工作台材料格空着、配方点不动**。

其他部分 26.3 基本都能吃：属性 id 会自动归一化（`generic.attack_damage` → `minecraft:attack_damage`）、`recipes/` 旧目录有专门扫描、材料 `{"tag": ...}` 对象能转、`MeleeWeaponId` 这个 NBT 键没变。所以**真正必改的只有标签**。

## 用法

需要 Python 3.8+，不装任何第三方库。

**Windows 拖拽**（最省事）：把 `.jar` 或 `.zip` 拖到 `run.bat` 上，松手。

**命令行：**

```bash
python convert.py "DeltaForce Melee Pack-0.2.0.jar"
```

输出默认是输入同目录的 `<包名>-renovated26.3.zip`，也可以自己指定：

```bash
python convert.py "包.jar" -o "输出.zip"
```

**已经解包成目录的：**

```bash
python convert.py "包目录" -o "输出目录"
```

## 装到哪

转换出来的 zip 或目录，放进：

```
.minecraft/tacz/
```

**不是 mods。** 老包是 Forge 的 mod jar，直接扔 mods 会被 NeoForge 拒绝加载；放进 `tacz/` 它才当内容包读。

服务器同理，放 `<服务端根目录>/tacz/`，然后服务端执行 `/tacz reload`，客户端按 **F3+T**。两边都得装。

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

- 转换完做一次静态自检：`display/melee/*.json` 里引用的模型、动画、状态机、贴图、槽位图标是否都存在。缺失会直接列出来。

## 它不改什么

模型、贴图、动画、Lua 脚本、音效、字段结构，一律不碰，JSON 也不重排。

如果你的包用了 26.3 已经删掉的字段，或者动画格式太老，脚本救不了，得手工改。

## 许可，这段重要

- **脚本本身是 MIT**，随便用、随便改。
- **被转换的包还是原作者的。** 这个仓库不包含也不会帮你分发任何资源。
- **不要把转换后的完整包传到 GitHub Release、CurseForge 或任何公开下载点**，除非你拿到了原作者授权。DeltaForce Melee Pack 的许可就是 All Rights Reserved，作者 LesRaisins Studio，公开再分发是侵权。
- TaCZ: Renovated 本体是 GPL-3.0。如果你改了它的代码，那部分必须继续 GPL-3.0，不能混进 MIT。

想给朋友用、给自己服务器用，没问题。想公开发布，先去要授权。

## 已知限制

- 只处理标签，不处理其他版本差异。
- 不认识的 `forge:` 标签会按「直通改成 `c:`」处理，并在输出里列出来提醒你确认。
- 自检只看文件在不在，不做格式校验，也不保证实机一定跑得起来。

## 实测过的包

- `[TACZ] DeltaForce Melee Pack 0.2.0`（xjqsh / LesRaisins Studio）：11 把刀，标签替换后静态检查全过，待实机验证。