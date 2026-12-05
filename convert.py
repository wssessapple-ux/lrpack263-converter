#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lrpack-converter
把 1.20.1 Forge 时代的 LRTactical 内容包（近战 / 投掷 / 消耗品）转成新版能加载的形式。

支持两个目标：
  neoforge263  TaCZ: Renovated 26.3（NeoForge，MC 26.3）——只改标签
  fabric1211   TaCZ: Refabricated 1.21.1 + LRTactical Fabric——改标签 + 重写配方结构

用法：
    python convert.py <包.jar | 包.zip | 包目录> [-t neoforge263|fabric1211] [-o 输出路径]

本脚本只处理你自己合法拥有的包。它不含任何美术资源。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

# ── Forge 老标签 → NeoForge c: 标签 ────────────────────────────────────────────
# 大部分标签 NeoForge 是照搬名字的（forge:ingots/iron → c:ingots/iron），
# 下面这些是名字真的变了的，必须单独列。键不带 "forge:" 前缀。
EXACT_TAGS = {
    "leather": "c:leathers",
    "leathers": "c:leathers",
    "string": "c:strings",
    "strings": "c:strings",
    "glass": "c:glass_blocks",
    "glass_blocks": "c:glass_blocks",
    "glass_panes": "c:glass_panes",
    "gunpowder": "c:gunpowders",
    "gunpowders": "c:gunpowders",
    "slimeball": "c:slime_balls",
    "slimeballs": "c:slime_balls",
    "nether_star": "c:nether_stars",
    "ender_pearl": "c:ender_pearls",
    "ender_pearls": "c:ender_pearls",
    "blaze_rod": "c:rods/blaze",
    "blaze_powder": "c:dusts/blaze",
    "bone": "c:bones",
    "bones": "c:bones",
    "feather": "c:feathers",
    "feathers": "c:feathers",
    "egg": "c:eggs",
    "eggs": "c:eggs",
    "sugar": "c:sugars",
    "paper": "c:papers",
}

# 这些前缀 NeoForge 是照搬 Forge 命名的，直通 c: 就是对的，不用报警。
KNOWN_PREFIXES = (
    "ingots/", "nuggets/", "gems/", "dusts/", "ores/", "storage_blocks/",
    "raw_materials/", "dyes/", "rods/", "plates/", "crops/", "seeds/",
    "tools/", "armors/", "chests/", "barrels/",
)

FORGE_REF = re.compile(r"forge:([A-Za-z0-9_./-]+)")
RECIPE_DIR = re.compile(r"^(data/[^/]+/)recipes/(.*)$", re.IGNORECASE)

TEXT_EXT = {".json", ".mcmeta", ".lang", ".txt"}

TARGETS = {
    "neoforge263": {
        "label": "TaCZ: Renovated 26.3 (NeoForge / MC 26.3)",
        "suffix": "-renovated26.3",
        "rewrite_recipes": False,
    },
    "fabric1211": {
        "label": "TaCZ: Refabricated 1.21.1 + LRTactical Fabric",
        "suffix": "-fabric1211",
        "rewrite_recipes": True,
    },
}


class Stats:
    def __init__(self) -> None:
        self.count = 0
        self.files = 0
        self.mapped: dict[str, str] = {}
        self.unknown: set[str] = set()
        self.skipped_decode: list[str] = []
        self.renamed: list[tuple[str, str]] = []
        self.recipes_rewritten = 0
        self.recipe_errors: list[str] = []


def map_tag(tag: str, stats: Stats) -> str:
    """forge:* → c:*，返回新标签（不含 # 前缀）。"""
    if not tag.startswith("forge:"):
        return tag
    body = tag[len("forge:"):]
    old = "forge:" + body
    if body in EXACT_TAGS:
        new = EXACT_TAGS[body]
    else:
        new = "c:" + body
        if not body.startswith(KNOWN_PREFIXES):
            stats.unknown.add(old)
    stats.mapped[old] = new
    stats.count += 1
    return new


def convert_text(text: str, stats: Stats) -> str:
    def repl(match: re.Match[str]) -> str:
        return map_tag("forge:" + match.group(1), stats)

    return FORGE_REF.sub(repl, text)


def read_text(data: bytes) -> str | None:
    for enc in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def should_convert(rel: str) -> bool:
    low = rel.lower()
    if low.startswith("meta-inf/"):
        return False
    return Path(low).suffix in TEXT_EXT


def looks_like_pack(files: list[str]) -> bool:
    return any(f == "gunpack.meta.json" for f in files)


# ── 1.21.1 Fabric 的配方重写 ──────────────────────────────────────────────────
def to_snbt(value) -> str:
    """把 JSON 值序列化成 SNBT，用于 custom_data 组件。"""
    if isinstance(value, bool):
        return "1b" if value else "0b"
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ",".join(to_snbt(v) for v in value) + "]"
    if isinstance(value, dict):
        parts = [f"{k}:{to_snbt(v)}" for k, v in value.items()]
        return "{" + ",".join(parts) + "}"
    return "{}"


def normalize_ingredient(value, stats: Stats):
    """老包的材料写法 → 1.21.1 codec 认的写法。"""
    if isinstance(value, str):
        return "#" + map_tag(value[1:], stats) if value.startswith("#") else value

    if isinstance(value, list):
        return [normalize_ingredient(v, stats) for v in value]

    if isinstance(value, dict):
        tag = value.get("tag")
        if isinstance(tag, str):
            return "#" + map_tag(tag, stats)
        item = value.get("item")
        if isinstance(item, str) and "nbt" not in value:
            return item
        # 带 nbt 的材料（旧写法）在 1.21.1 上没有等价物，原样留着
        return value

    return value


def convert_recipe_object(obj: dict, stats: Stats) -> dict:
    """把一条 gun_smith_table_crafting 配方改写成 1.21.1 的形式。"""
    materials = obj.get("materials")
    if isinstance(materials, list):
        for line in materials:
            if isinstance(line, dict) and "item" in line:
                line["item"] = normalize_ingredient(line["item"], stats)

    result = obj.get("result")
    if isinstance(result, dict) and result.get("type") == "custom":
        item = result.get("item")
        # 老写法：item 是个对象 {item: id, nbt: {...}}
        if isinstance(item, dict) and isinstance(item.get("item"), str):
            new_item = {"id": item["item"]}
            nbt = item.get("nbt")
            if isinstance(nbt, dict) and nbt:
                new_item["components"] = {"minecraft:custom_data": to_snbt(nbt)}
            result["item"] = new_item

    stats.recipes_rewritten += 1
    return obj


def rewrite_recipe_text(text: str, path: str, stats: Stats) -> str | None:
    """返回改写后的 JSON 文本；无法解析时返回 None。"""
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        stats.recipe_errors.append(path)
        return None
    if not isinstance(obj, dict) or obj.get("type") != "tacz:gun_smith_table_crafting":
        return None
    obj = convert_recipe_object(obj, stats)
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


# ── 资源引用自检 ──────────────────────────────────────────────────────────────
def check_assets(entries: dict[str, bytes], report: list[str]) -> None:
    displays = [p for p in entries if re.match(r"^assets/[^/]+/display/melee/.*\.json$", p)]
    if not displays:
        return

    present = set(entries)
    missing = 0
    for path in displays:
        text = read_text(entries[path])
        if text is None:
            continue
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            report.append(f"  ! {path} 不是合法 JSON：{exc}")
            missing += 1
            continue

        ns_of_display = path.split("/")[1]

        def resolve(key: str, suffix: str, folder: str) -> str:
            value = data.get(key)
            if not value:
                return ""
            if ":" in value:
                ns, res = value.split(":", 1)
            else:
                ns, res = ns_of_display, value
            return f"assets/{ns}/{folder}/{res}{suffix}"

        targets = {
            "model": resolve("model", ".json", "geo_models"),
            "animation": resolve("animation", ".animation.json", "animations"),
            "state_machine": resolve("state_machine", ".lua", "scripts"),
            "texture": resolve("texture", ".png", "textures"),
            "slot_texture": resolve("slot_texture", ".png", "textures"),
        }
        for field, target in targets.items():
            if target and target not in present:
                report.append(f"  ! {path}：{field} 指向的文件不存在 -> {target}")
                missing += 1

    if missing == 0:
        report.append(f"  资源引用自检通过（{len(displays)} 个 display）")


# ── 主流程 ────────────────────────────────────────────────────────────────────
def convert_entries(entries: dict[str, bytes], target: dict, stats: Stats) -> dict[str, bytes]:
    rewrite = target["rewrite_recipes"]
    out: dict[str, bytes] = {}

    for path, data in entries.items():
        new_path = path
        if rewrite:
            m = RECIPE_DIR.match(path)
            if m:
                new_path = f"{m.group(1)}recipe/{m.group(2)}"
                stats.renamed.append((path, new_path))

        if not should_convert(new_path):
            out[new_path] = data
            continue

        text = read_text(data)
        if text is None:
            stats.skipped_decode.append(path)
            out[new_path] = data
            continue

        changed = False

        if rewrite and "/recipe/" in "/" + new_path:
            rewritten = rewrite_recipe_text(text, path, stats)
            if rewritten is not None:
                text = rewritten
                changed = True

        if not rewrite or not changed:
            converted = convert_text(text, stats)
            if converted != text:
                text = converted
                changed = True

        if changed:
            out[new_path] = text.encode("utf-8")
            stats.files += 1
        else:
            out[new_path] = data

    return out


def convert_zip(src: Path, dst: Path, target: dict, keep_meta: bool, do_check: bool) -> int:
    stats = Stats()
    entries: dict[str, bytes] = {}

    with zipfile.ZipFile(src) as zin:
        for info in zin.infolist():
            if info.is_dir():
                continue
            if not keep_meta and info.filename.lower().startswith("meta-inf/"):
                continue
            entries[info.filename] = zin.read(info)

    if not looks_like_pack(list(entries)):
        print("  ! 警告：包根目录没有 gunpack.meta.json，TACZ 可能不会加载它。", file=sys.stderr)

    entries = convert_entries(entries, target, stats)

    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for path, data in entries.items():
            zout.writestr(path, data)

    if do_check:
        report: list[str] = []
        check_assets(entries, report)
        print("\n".join(report))

    print_summary(stats, dst, target, len(entries))
    return 0


def convert_dir(src: Path, dst: Path, target: dict, keep_meta: bool, do_check: bool) -> int:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    if not keep_meta:
        meta = dst / "META-INF"
        if meta.exists():
            shutil.rmtree(meta)

    stats = Stats()
    entries: dict[str, bytes] = {}
    for file in sorted(dst.rglob("*")):
        if file.is_file():
            entries[file.relative_to(dst).as_posix()] = file.read_bytes()

    converted = convert_entries(entries, target, stats)

    shutil.rmtree(dst)
    for rel, data in converted.items():
        out_file = dst / rel
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_bytes(data)

    if do_check:
        report: list[str] = []
        check_assets(converted, report)
        print("\n".join(report))

    print_summary(stats, dst, target, 0)
    return 0


def print_summary(stats: Stats, dst: Path, target: dict, entry_count: int) -> None:
    print()
    print(f"输出：{dst}")
    print(f"目标：{target['label']}")
    if entry_count:
        print(f"文件数：{entry_count}")
    print(f"改写文件：{stats.files}，标签引用：{stats.count} 处")
    if stats.renamed:
        print(f"配方目录迁移：{len(stats.renamed)} 个（recipes/ → recipe/）")
    if stats.recipes_rewritten:
        print(f"配方结构重写：{stats.recipes_rewritten} 条（材料 / result 转 1.21.1 写法）")
    if stats.mapped:
        print("标签映射：")
        for old, new in sorted(stats.mapped.items()):
            print(f"  {old}  ->  {new}")
    if stats.unknown:
        print()
        print("以下标签没有专门映射，按『forge: 换 c:』直通处理，建议人工确认目标标签是否真的存在：")
        for old in sorted(stats.unknown):
            print(f"  {old}  ->  {stats.mapped.get(old, '?')}")
    if stats.recipe_errors:
        print()
        print("以下配方 JSON 解析失败，已跳过（原文件保持不变）：")
        for item in stats.recipe_errors:
            print(f"  {item}")
    if stats.skipped_decode:
        print()
        print("以下文件不是 UTF-8，已跳过：")
        for item in stats.skipped_decode:
            print(f"  {item}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="把 1.20.1 Forge 的 LRTactical 内容包转成新版可用形式",
    )
    parser.add_argument("input", help="包的 .jar / .zip 文件，或者已解包的目录")
    parser.add_argument("-t", "--target", choices=sorted(TARGETS), default="neoforge263",
                        help="目标版本（默认 neoforge263）")
    parser.add_argument("-o", "--output", help="输出路径（默认与输入同目录）")
    parser.add_argument("--keep-meta", action="store_true", help="保留 META-INF 不删")
    parser.add_argument("--no-check", action="store_true", help="跳过资源引用自检")
    args = parser.parse_args()

    target = TARGETS[args.target]
    src = Path(args.input).expanduser().resolve()
    if not src.exists():
        print(f"找不到：{src}", file=sys.stderr)
        return 2

    if src.is_dir():
        dst = (Path(args.output).expanduser().resolve() if args.output
               else src.with_name(src.name + target["suffix"]))
        print(f"输入目录：{src}")
        return convert_dir(src, dst, target, args.keep_meta, not args.no_check)

    if src.suffix.lower() not in (".jar", ".zip"):
        print("输入必须是 .jar、.zip 或目录", file=sys.stderr)
        return 2

    dst = (Path(args.output).expanduser().resolve() if args.output
           else src.with_name(src.stem + target["suffix"] + ".zip"))
    print(f"输入包：{src.name}")
    print(f"目标版本：{target['label']}")
    return convert_zip(src, dst, target, args.keep_meta, not args.no_check)


if __name__ == "__main__":
    sys.exit(main())