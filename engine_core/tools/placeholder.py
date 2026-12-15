"""生成占位立绘与背景 —— 纯标准库实现，不依赖 Pillow。

**为什么不用 Pillow**：这个工具要保证在任何一台机器上都能直接跑通
（包括队友的电脑、CI 环境、还没配好环境的笔记本）。多加一个依赖就多一个
"装不上就卡住"的风险点。PNG 格式用 zlib + struct 手写只有几十行。

**为什么需要它**：Ren'Py 的 `show zhang_wei normal` 在图片缺失时会直接报
image not found，游戏根本进不去。美术的图还没交付，但程序必须先能跑通全流程。

本脚本生成纯色占位图，占据正确的文件名与尺寸，让演出层先跑起来。
美术的正式立绘交付后，直接覆盖同名文件即可，无需改任何代码。

用法:
    python -m tools.placeholder          # 生成全部占位图
    python -m tools.placeholder --clean  # 删除所有占位图（人工确认后再用）
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
IMAGE_DIR = PROJECT_ROOT / "renpy" / "game" / "images"

SPRITE_SIZE = (1200, 1600)   # 立绘（含透明通道）
BG_SIZE = (1920, 1080)        # 背景


# ============================================================
# PNG 编码（纯标准库）
# ============================================================

def _chunk(tag: bytes, data: bytes) -> bytes:
    """PNG 数据块：长度 + 类型 + 数据 + CRC32。"""
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def write_png(path: Path, width: int, height: int, row_fn) -> None:
    """写出 PNG。row_fn(y) 返回该行的 bytes（长度 = width * 4）。

    按行生成而非逐像素 —— 逐像素在 1920x1080 下要 200 万次函数调用，
    实测 74 秒；按行只需 1080 次，快 100 倍以上。
    """
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # 每行的 filter byte，0 = None
        raw += row_fn(y)

    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    png += _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += _chunk(b"IEND", b"")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def _hash_color(seed: str) -> tuple[int, int, int]:
    """由字符串生成稳定颜色（同种子永远同色）。"""
    h = 0
    for ch in seed.encode("utf-8"):
        h = (h * 31 + ch) & 0xFFFFFFFF
    # 用黄金角推进的色相
    hue = (h % 3600) / 3600.0
    import colorsys

    r, g, b = colorsys.hsv_to_rgb(hue, 0.45, 0.62)
    return (int(r * 255), int(g * 255), int(b * 255))


# ============================================================
# 占位图生成
# ============================================================

def _sprite_row_factory(char_id: str, expression: str):
    """立绘行工厂：简化人形 + 表情标记条。

    每行按 x 切成若干段，每段填充同一种像素。
    段的格式是 (end_x, pixel) —— 表示"从当前位置填到 end_x"。
    """
    color = _hash_color(f"{char_id}/{expression}")
    w, h = SPRITE_SIZE
    cx = w // 2

    # 表情不同，用不同明度区分
    shift = {"normal": 0, "smile": 18, "sad": -14, "angry": -26}.get(expression, 0)
    body_px = bytes(max(0, min(255, c + shift)) for c in color) + b"\xff"
    transparent = b"\x00\x00\x00\x00"

    # 表情标记条（头部左侧）
    tag_x0, tag_x1 = 40, 300
    tag_y0, tag_y1 = 200, 290

    def row(y: int) -> bytes:
        segs: list[tuple[int, bytes]] = []

        # 先确定这一行主体的横向范围
        if 180 <= y <= 620:
            x0, x1 = cx - 220, cx + 220          # 头
        elif 600 < y <= h:
            x0, x1 = cx - 300, cx + 300          # 身体
        else:
            x0 = x1 = -1

        # 表情标记条画在主体左侧（仅头部行）
        if tag_y0 <= y <= tag_y1 and x0 > tag_x1:
            for i, m in enumerate([255, 255, 255, 255, 120]):
                sx = tag_x0 + (tag_x1 - tag_x0) // 5 * i
                segs.append((sx, transparent))
                segs.append((sx + (tag_x1 - tag_x0) // 5, bytes((m, m, m, 255))))
            segs.append((tag_x1, transparent))

        if x0 >= 0:
            segs.append((x0, transparent))       # 主体左侧留空
            segs.append((x1 + 1, body_px))       # 主体
        segs.append((w, transparent))           # 主体右侧留空

        out = bytearray()
        pos = 0
        for end, px in segs:
            if end <= pos:
                continue
            out += px * (end - pos)
            pos = end
        if pos < w:
            out += transparent * (w - pos)
        return bytes(out)

    return row


def _background_row_factory(name: str):
    """背景行工厂：上下分色 + 网格线。"""
    w, h = BG_SIZE
    horizon = h // 2
    transparent = b"\x00\x00\x00\x00"

    def row(y: int) -> bytes:
        base = (46, 54, 64) if y < horizon else (38, 42, 48)
        grid = bytes(min(255, v + 14) for v in base) + b"\xff"
        plain = bytes(base) + b"\xff"

        out = bytearray()
        pos = 0
        for gx in range(0, w, 200):
            n = min(200, w - gx)
            out += grid * n
            pos = gx + n
            if pos < w:
                out += plain * min(200, w - pos)
                pos = min(w, pos + 200)
        if pos < w:
            out += plain * (w - pos)
        return bytes(out)

    return row


def _load_items(fname: str, key: str) -> list[dict]:
    data = json.loads((PROJECT_ROOT / "game_data" / fname).read_text(encoding="utf-8"))
    return data[key] if isinstance(data, dict) else data


def generate_sprites() -> int:
    items = _load_items("expressions.json", "expressions")
    for item in items:
        out = IMAGE_DIR / item["filename"]
        write_png(
            out, SPRITE_SIZE[0], SPRITE_SIZE[1],
            _sprite_row_factory(item["char_id"], item["name"]),
        )
    print(f"生成占位立绘 {len(items)} 张 -> {IMAGE_DIR}")
    return len(items)


def generate_backgrounds() -> int:
    items = _load_items("backgrounds.json", "backgrounds")
    for item in items:
        out = IMAGE_DIR / item["filename"]
        write_png(
            out, BG_SIZE[0], BG_SIZE[1],
            _background_row_factory(item["name"]),
        )
    print(f"生成占位背景 {len(items)} 张 -> {IMAGE_DIR}")
    return len(items)


def clean() -> int:
    """删除所有占位图。

    注意：删除是按 game_data 中登记的文件名进行的。
    如果美术已用同名文件交付真图，会被一并删掉 —— 请人工确认后再用。
    """
    removed = 0
    for fname, key in (("expressions.json", "expressions"), ("backgrounds.json", "backgrounds")):
        for item in _load_items(fname, key):
            p = IMAGE_DIR / item["filename"]
            if p.exists():
                p.unlink()
                removed += 1
    print(f"已删除 {removed} 个占位图文件")
    print("注意：如果美术已用同名文件交付真图，会被一并删除，请人工确认")
    return removed


def main() -> int:
    parser = argparse.ArgumentParser(description="生成占位立绘与背景（纯标准库，无需 Pillow）")
    parser.add_argument("--clean", action="store_true", help="删除占位图")
    args = parser.parse_args()

    if args.clean:
        clean()
        return 0

    n1 = generate_sprites()
    n2 = generate_backgrounds()
    print()
    print("现在可以运行游戏了。美术交付真图后直接覆盖同名文件即可。")
    print("提示：占位图是 .png 扩展名但内容为纯色，正式交付请用同名文件覆盖。")
    return 0 if (n1 or n2) else 1


if __name__ == "__main__":
    raise SystemExit(main())
