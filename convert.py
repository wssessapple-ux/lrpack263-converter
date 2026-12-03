#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lrpack263-converter
把 1.20.1 Forge 时代的 LRTactical 内容包（近战 / 投掷 / 消耗品）
转成 TaCZ: Renovated 26.3 (NeoForge, MC 26.3) 可以直接加载的形式。

它只做三件事：
  1. 去掉 META-INF（旧 Forge 的 mods.toml 会让人误以为要扔进 mods 目录）
  2. 把 JSON 里 Forge 时代的 forge:* 标签引用改写成 NeoForge 的 c:*
  3. 转换后做一次资源引用自检（模型 / 动画 / 脚本 / 贴图是否齐全）

不改模型、贴图、动画、音效、Lua 脚本，也不重排 JSON 格式。

用法：
    python convert.py <包.jar | 包.zip | 包目录> [-o 输出路径] [--keep-meta] [--no-check]

本脚本只处理你自己合法拥有的包。它不含任何美术资源。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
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

TEXT_EXT = {".json", ".mcmeta", ".lang", ".txt"}


class Stats:
    def __init__(self) -> None:
        self.count = 0
        self.files = 0
        self.mapped: dict[str, str] = {}
        self.unknown: set[str] = set()
        self.skipped_decode: list[str] = []


def convert_text(text: str, stats: Stats) -> str:
    def repl(match: re.Match[str]) -> str:
        body = match.group(1)
        old = "forge:" + body
        if body in EXACT_TAGS:
            new = EXACT_TAGS[body]
        elif body.startswith(KNOWN_PREFIXES):
            new = "c:" + body
        else:
            new = "c:" + body
            stats.unknown.add(old)
        stats.mapped[old] = new
        stats.count += 1
        return new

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


# ── 资源引用自检 ──────────────────────────────────────────────────────────────
def check_assets(entries: dict[str, bytes], report: list[str]) -> None:
    """检查 display/melee/*.json 引用的模型、动画、脚本、贴图是否存在。"""
    displays = [p for p in entries if re.match(r"^assets/[^/]+/display/melee/.*\.json$", p)]
    if not displays:
        return

    present = set(entries)
    missing = 0
    for path in displays:
        raw = entries[path]
        text = read_text(raw)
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
def convert_zip(src: Path, dst: Path, keep_meta: bool, do_check: bool) -> int:
    stats = Stats()
    entries: dict[str, bytes] = {}

    with zipfile.ZipFile(src) as zin:
        names = [i.filename for i in zin.infolist() if not i.is_dir()]
        for info in zin.infolist():
            if info.is_dir():
                continue
            if not keep_meta and info.filename.lower().startswith("meta-inf/"):
                continue
            entries[info.filename] = zin.read(info)

    if not looks_like_pack(list(entries)):
        print("  ! 警告：包根目录没有 gunpack.meta.json，TACZ 可能不会加载它。", file=sys.stderr)

    for path in list(entries):
        if not should_convert(path):
            continue
        text = read_text(entries[path])
        if text is None:
            stats.skipped_decode.append(path)
            continue
        new_text = convert_text(text, stats)
        if new_text != text:
            entries[path] = new_text.encode("utf-8")
            stats.files += 1

    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for path, data in entries.items():
            zout.writestr(path, data)

    if do_check:
        report: list[str] = []
        check_assets(entries, report)
        print("\n".join(report))

    print_summary(stats, dst, len(entries))
    return 0


def convert_dir(src: Path, dst: Path, keep_meta: bool, do_check: bool) -> int:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    if not keep_meta:
        meta = dst / "META-INF"
        if meta.exists():
            shutil.rmtree(meta)

    stats = Stats()
    for file in sorted(dst.rglob("*")):
        if not file.is_file():
            continue
        rel = file.relative_to(dst).as_posix()
        if not should_convert(rel):
            continue
        raw = file.read_bytes()
        text = read_text(raw)
        if text is None:
            stats.skipped_decode.append(rel)
            continue
        new_text = convert_text(text, stats)
        if new_text != text:
            file.write_bytes(new_text.encode("utf-8"))
            stats.files += 1

    if do_check:
        entries = {
            f.relative_to(dst).as_posix(): f.read_bytes()
            for f in dst.rglob("*")
            if f.is_file()
        }
        report: list[str] = []
        check_assets(entries, report)
        print("\n".join(report))

    print_summary(stats, dst, 0)
    return 0


def print_summary(stats: Stats, dst: Path, entry_count: int) -> None:
    print()
    print(f"输出：{dst}")
    if entry_count:
        print(f"文件数：{entry_count}")
    print(f"改写文件：{stats.files}，标签引用：{stats.count} 处")
    if stats.mapped:
        print("标签映射：")
        for old, new in sorted(stats.mapped.items()):
            print(f"  {old}  ->  {new}")
    if stats.unknown:
        print()
        print("以下标签没有专门映射，按『forge: 换 c:』直通处理，建议人工确认目标标签是否真的存在：")
        for old in sorted(stats.unknown):
            print(f"  {old}  ->  {stats.mapped.get(old, '?')}")
    if stats.skipped_decode:
        print()
        print("以下文件不是 UTF-8，已跳过：")
        for item in stats.skipped_decode:
            print(f"  {item}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="把 1.20.1 Forge 的 LRTactical 内容包转成 TaCZ: Renovated 26.3 可用形式",
    )
    parser.add_argument("input", help="包的 .jar / .zip 文件，或者已解包的目录")
    parser.add_argument("-o", "--output", help="输出路径（默认与输入同目录）")
    parser.add_argument("--keep-meta", action="store_true", help="保留 META-INF 不删")
    parser.add_argument("--no-check", action="store_true", help="跳过资源引用自检")
    args = parser.parse_args()

    src = Path(args.input).expanduser().resolve()
    if not src.exists():
        print(f"找不到：{src}", file=sys.stderr)
        return 2

    if src.is_dir():
        dst = Path(args.output).expanduser().resolve() if args.output else src.with_name(src.name + "-renovated26.3")
        print(f"输入目录：{src}")
        return convert_dir(src, dst, args.keep_meta, not args.no_check)

    if src.suffix.lower() not in (".jar", ".zip"):
        print("输入必须是 .jar、.zip 或目录", file=sys.stderr)
        return 2

    dst = Path(args.output).expanduser().resolve() if args.output else src.with_name(src.stem + "-renovated26.3.zip")
    print(f"输入包：{src.name}")
    print(f"目标版本：TaCZ: Renovated 26.3 (NeoForge / MC 26.3)")
    return convert_zip(src, dst, args.keep_meta, not args.no_check)


if __name__ == "__main__":
    sys.exit(main())