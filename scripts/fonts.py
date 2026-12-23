"""字体探测与回退：候选必须真的能画出要用的汉字，而不是名字对得上。

为什么需要：模板主题字体常写 Microsoft YaHei，Windows 有、Linux 没有；
Windows 上还有 SimHei/SimSun 兜底，Linux 容器里这些都没有，只剩 DejaVu 这类
无中文字形的字体，中文会渲染成方块。所以这里做两件事：
1) 候选链按常见桌面系统字体排序，Windows 与 Linux 字体都在链上；
2) 用 FreeType/cmap 逐字验证候选是否覆盖本文要用的全部汉字，不按名字假设。

用法：
    python scripts/fonts.py [--preferred "Microsoft YaHei"] [--text "中文样张"]
输出：
    {requested, chosen, available, cjk_ok, chain, fallback_reason, font_file, coverage}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# 常见中文字体在不同系统的落地文件名；顺序即优先级（Windows → Linux → macOS → 兜底）
CANDIDATES = [
    ("Microsoft YaHei", ["msyh.ttc", "msyh.ttf", "msyhbd.ttc"]),
    ("Noto Sans CJK SC", ["NotoSansCJK-Regular.ttc", "NotoSansCJKsc-Regular.otf", "NotoSansSC-Regular.otf", "NotoSansCJK-Regular.otf"]),
    ("Source Han Sans SC", ["SourceHanSansSC-Regular.otf", "SourceHanSansSC-Regular.ttc", "SourceHanSans-Regular.otf"]),
    ("WenQuanYi Zen Hei", ["wqy-zenhei.ttc", "wqy-zenhei.ttf"]),
    ("SimHei", ["simhei.ttf"]),
    ("SimSun", ["simsun.ttc"]),
    ("PingFang SC", ["PingFang.ttc"]),
    ("Arial Unicode MS", ["arialuni.ttf"]),
    ("DejaVu Sans", ["DejaVuSans.ttf"]),
    ("Calibri", ["calibri.ttf", "calibrib.ttf"]),
    ("Arial", ["arial.ttf", "arialbd.ttf"]),
]

DEFAULT_DIRS = [
    Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
    Path.home() / ".fonts",
    Path.home() / ".local/share/fonts",
    Path("/System/Library/Fonts"),
    Path("/Library/Fonts"),
]

BLOCK_ENV = "DECK_FONT_BLOCK"  # 逗号分隔的字体名，模拟“这台机器没装这个字体”
DIRS_ENV = "DECK_FONT_DIRS"  # 分号分隔的字体目录，用来模拟“系统里一个中文字体都没有”


def _blocked():
    raw = os.environ.get(BLOCK_ENV, "")
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def font_dirs():
    raw = os.environ.get(DIRS_ENV, "")
    if raw.strip():
        return [Path(p) for p in raw.split(";") if p.strip()]
    return DEFAULT_DIRS


def _find_file(filenames):
    for root in font_dirs():
        if not root.exists():
            continue
        for name in filenames:
            direct = root / name
            if direct.exists():
                return str(direct)
            for path in root.rglob(name):
                return str(path)
    return None


def installed():
    names = []
    for name, files in CANDIDATES:
        path = _find_file(files)
        if path:
            names.append({"name": name, "file": path})
    return names


def cjk_chars(text):
    """取文本里要用到的汉字（去重，去掉标点与拉丁字符）。"""
    return sorted({ch for ch in text or "" if "\u4e00" <= ch <= "\u9fff"})


def coverage(font_file, chars):
    """用 cmap 逐字验证覆盖；返回 (ok, missing_count, missing_sample, cmap_size)。"""
    if not font_file:
        return False, len(chars), chars[:5], 0
    try:
        from fontTools.ttLib import TTFont

        font = TTFont(font_file, fontNumber=0, lazy=True)
        cmap = font.getBestCmap()
        missing = [ch for ch in chars if ord(ch) not in cmap]
        font.close()
    except Exception as exc:  # 字体损坏或格式不支持
        return False, len(chars), chars[:5], 0
    return (not missing), len(missing), missing[:5], len(cmap)


def resolve(preferred=None, text=""):
    blocked = _blocked()
    chars = cjk_chars(text)
    avail = [item for item in installed() if item["name"].lower() not in blocked]
    chain = [item["name"] for item in avail]
    wanted = preferred or "Microsoft YaHei"

    # 先看候选里有没有真正覆盖全部汉字的
    covering = []
    report = []
    for item in avail:
        ok, missing, sample, size = coverage(item["file"], chars)
        report.append({"name": item["name"], "covers": ok, "missing": missing, "sample": sample, "cmap": size})
        if ok:
            covering.append(item)

    for item in covering:
        if item["name"].lower() == wanted.lower():
            return {
                "requested": wanted,
                "chosen": item["name"],
                "available": True,
                "cjk_ok": True,
                "chain": chain,
                "fallback_reason": None,
                "font_file": item["file"],
                "coverage": report,
                "required_chars": len(chars),
            }
    if covering:
        return {
            "requested": wanted,
            "chosen": covering[0]["name"],
            "available": False,
            "cjk_ok": True,
            "chain": chain,
            "fallback_reason": "FONT_NOT_INSTALLED:%s" % wanted,
            "font_file": covering[0]["file"],
            "coverage": report,
            "required_chars": len(chars),
        }

    # 一个中文字体都没有：不选“看起来像中文”的字体，直接进入仅英文模式
    fallback = next((item for item in avail if item["name"] in ("DejaVu Sans", "Arial", "Calibri")), avail[0] if avail else None)
    return {
        "requested": wanted,
        "chosen": fallback["name"] if fallback else None,
        "available": False,
        "cjk_ok": False,
        "chain": chain,
        "fallback_reason": "NO_CJK_FONT" if chars else None,
        "font_file": fallback["file"] if fallback else None,
        "coverage": report,
        "required_chars": len(chars),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preferred", default=None)
    ap.add_argument("--text", default="中文样张 论文汇报 结果与讨论")
    args = ap.parse_args()
    print(json.dumps(resolve(args.preferred, args.text), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())