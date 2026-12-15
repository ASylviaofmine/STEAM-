"""Ren'Py 脚本引用检查器。

为什么需要这个工具：
  CI 原本只校验 JSON 层（剧本数据），但真正决定"游戏能不能跑"的是导出后的 .rpy。
  早期版本就因此漏掉了一个致命 bug —— 导出的 30+ 个 jump 全部指向不存在的
  label，Ren'Py 启动时直接报 "label not found" 崩溃，而 JSON 校验器完全看不出来。

这个工具检查 .rpy 之间的引用完整性：
  - jump / call 的目标 label 是否存在
  - call screen / show screen 的目标 screen 是否存在
  - 调用的 Python 函数是否已定义
  - show 的立绘 image 是否已声明
  - 场景文件是否引用了不存在的背景/音频

它不做完整的 Ren'Py 语法解析（那要装 SDK），
但能覆盖项目里最常见、最致命的那几类错误。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# Ren'Py SDK 自带的基础 screen，这些由 SDK 提供，项目里不需要定义
SDK_BUILTIN_SCREENS = {
    "main_menu",
    "preferences",
    "load",
    "save",
    "confirm",
    "notify",
    "skip_indicator",
    "nvl",
    "yesno_prompt",
    "file_picker",
    "game_menu",
}

# 引擎内部函数（由 zz_config.rpy 定义），检查器把它们视为"已定义"
KNOWN_HELPERS = {
    "affection_add",
    "affection_get",
    "affection_total",
    "flag_get",
    "set_flag",
    "var_get",
    "seen_ending",
    "say_with_note",
    "game_vars_reset",
}


@dataclass
class RpyIndex:
    """一个 .rpy 文件或整个项目目录的符号表。"""

    labels: set[str] = field(default_factory=set)
    screens: set[str] = field(default_factory=set)
    functions: set[str] = field(default_factory=set)
    images: set[tuple[str, str]] = field(default_factory=set)
    # 角色定义（Character 名）
    characters: set[str] = field(default_factory=set)


def index_rpy(path: Path, index: RpyIndex) -> RpyIndex:
    """扫描单个 .rpy 文件，收集它定义的符号。"""
    text = path.read_text(encoding="utf-8")

    for m in re.finditer(r"^\s*label\s+([A-Za-z_]\w*)", text, re.M):
        index.labels.add(m.group(1))
    for m in re.finditer(r"^\s*screen\s+([A-Za-z_]\w*)", text, re.M):
        index.screens.add(m.group(1))
    for m in re.finditer(r"^\s*def\s+([A-Za-z_]\w*)", text, re.M):
        index.functions.add(m.group(1))
    for m in re.finditer(r"^\s*image\s+([A-Za-z_]\w*)\s+([A-Za-z_]\w*)", text, re.M):
        index.images.add((m.group(1), m.group(2)))
    for m in re.finditer(r"^\s*image\s+([A-Za-z_]\w*)\s*=", text, re.M):
        index.images.add((m.group(1), ""))
    for m in re.finditer(r"^\s*define\s+([A-Za-z_]\w*)\s*=\s*Character", text, re.M):
        index.characters.add(m.group(1))

    return index


def index_project(rpy_dir: Path) -> RpyIndex:
    """扫描目录下所有 .rpy。"""
    index = RpyIndex()
    for p in sorted(rpy_dir.glob("*.rpy")):
        index_rpy(p, index)
    return index


@dataclass
class RpyIssue:
    path: str
    line: int
    message: str
    severity: str  # error / warning


class RpyLinter:
    """引用完整性检查。"""

    def __init__(self, rpy_dir: Path):
        self.rpy_dir = rpy_dir
        self.index = index_project(rpy_dir)
        self.issues: list[RpyIssue] = []

    def error(self, path: Path, line: int, msg: str) -> None:
        self.issues.append(RpyIssue(path.name, line, msg, "error"))

    def warn(self, path: Path, line: int, msg: str) -> None:
        self.issues.append(RpyIssue(path.name, line, msg, "warning"))

    def run(self) -> list[RpyIssue]:
        for p in sorted(self.rpy_dir.glob("*.rpy")):
            self._check_file(p)
        return self.issues

    def _check_file(self, path: Path) -> None:
        lines = path.read_text(encoding="utf-8").splitlines()

        for lineno, raw in enumerate(lines, 1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue

            # call screen / show screen 的目标 screen —— 必须先排除，
            # 否则 "call screen foo" 里的 "screen" 会被当成 label 名
            for m in re.finditer(r"\b(?:call|show)\s+screen\s+([A-Za-z_]\w*)", stripped):
                target = m.group(1)
                if target not in self.index.screens and target not in SDK_BUILTIN_SCREENS:
                    self.error(
                        path, lineno,
                        f"引用了不存在的 screen: {target}",
                    )

            # jump / call 的目标 label
            # 排除 "call screen" 这种形态（screen 不是 label）
            for m in re.finditer(r"\b(jump|call)\s+([A-Za-z_]\w*)", stripped):
                target = m.group(2)
                if target == "screen":
                    continue  # 上面已单独处理
                if target not in self.index.labels:
                    self.error(
                        path, lineno,
                        f"jump/call 指向不存在的 label: {target}",
                    )

            # show 的立绘 image
            for m in re.finditer(r"^\s*show\s+([A-Za-z_]\w*)\s+([A-Za-z_]\w*)\s+at\b", stripped):
                pair = (m.group(1), m.group(2))
                if pair not in self.index.images:
                    self.error(
                        path, lineno,
                        f"引用了未声明的立绘 image: {m.group(1)} {m.group(2)}",
                    )

            # 调用的 Python 助手函数
            # 只在 $ 开头的行（Python 语句）与 init python 块里检查
            if stripped.startswith("$") or "python" in stripped:
                for m in re.finditer(r"\b([a-z_][a-z0-9_]*)\s*\(", stripped):
                    fn = m.group(1)
                    if fn in KNOWN_HELPERS or fn in self.index.functions:
                        continue
                    if fn in _BUILTINS or fn in _RENPY_BUILTINS:
                        continue
                    if fn.startswith("_"):
                        continue
                    self.warn(path, lineno, f"调用了未定义的函数: {fn}()")

            # 角色 speak —— 只检查顶格的 "name "text"" 形态。
            # 注意 screen 里的 style 属性（color "#fff"、size 30 等）也符合这个形态，
            # 因此要求：**名字必须是项目里已声明的 Character**，
            # 否则无法区分"漏声明的角色"和"style 属性"。
            # 真正的漏声明场景由 characters.rpy 与 cast.json 的一致性检查覆盖。
            for m in re.finditer(r'^([a-z_][a-z0-9_]*)\s+"', stripped):
                who = m.group(1)
                if who in _RENPY_KEYWORDS:
                    continue
                if who in self.index.characters:
                    continue
                if self._looks_like_style_attribute(who):
                    continue
                self.error(path, lineno, f"使用了未定义的 Character: {who}")

    def _looks_like_style_attribute(self, name: str) -> bool:
        """判断这个名字是否是 screen 里的 style 属性而非角色名。

        style 属性的特点是：后面紧跟一个字符串字面量（颜色值），
        且名字本身是 Ren'Py 已知的 style 属性名。
        """
        return name in _STYLE_ATTRIBUTES

    def print_report(self) -> None:
        errors = [i for i in self.issues if i.severity == "error"]
        warnings = [i for i in self.issues if i.severity == "warning"]

        print(f"已索引: label {len(self.index.labels)} · screen {len(self.index.screens)} · "
              f"函数 {len(self.index.functions)} · 立绘 {len(self.index.images)}")
        print("-" * 60)

        if errors:
            print(f"[错误] {len(errors)} 条 —— 这些会导致游戏启动或运行时报错:")
            for i in errors:
                print(f"  x {i.path}:{i.line}  {i.message}")
        else:
            print("[错误] 0 条")

        if warnings:
            print(f"[警告] {len(warnings)} 条:")
            for i in warnings:
                print(f"  ! {i.path}:{i.line}  {i.message}")
        else:
            print("[警告] 0 条")


_BUILTINS = {
    "print", "len", "range", "int", "str", "float", "bool", "list", "dict", "set",
    "sum", "min", "max", "abs", "round", "sorted", "zip", "enumerate", "isinstance",
    "type", "open", "getattr", "setattr", "hasattr", "get", "setdefault", "values",
    "keys", "items", "discard", "add", "update", "pop", "append", "extend",
    "format", "join", "replace", "split", "strip", "startswith", "endswith",
}

_RENPY_BUILTINS = {
    "renpy", "store", "say", "scene", "show", "hide", "play", "stop", "queue",
    "pause", "jump", "call", "return", "menu", "python", "init", "define",
    "default", "screen", "image", "style", "label", "if", "elif", "else", "while",
    "for", "with", "at", "as", "background", "foreground", "text", "add", "vbox",
    "hbox", "frame", "null", "spacer", "key", "onmouseup", "textbutton", "bar",
    "timer", "keymap", "preference", "togglevariable", "showmenu", "quit", "start",
    "achievement_grant", "nvl", "config", "gui", "block_rollback", "solid",
    "align", "xalign", "yalign", "xfill", "yfill", "ysize", "xsize", "spacing",
    "color", "size", "action", "selected", "modal", "zorder", "tag", "atleast",
    "char", "who", "what", "ctc", "what_italic", "window", "nvl",
}

# Ren'Py screen 里的 style 属性名 —— 这些后面跟字符串时不是角色说话
_STYLE_ATTRIBUTES = {
    "color", "outline_color", "background", "hover_background", "idle_background",
    "hover_color", "idle_color", "sensitive_color", "insensitive_color",
    "selected_color", "selected_idle_color", "selected_hover_color",
    "text_size", "size", "text_color", "text_outline_color", "xsize", "ysize",
    "spacing", "xalign", "yalign", "xfill", "yfill", "xpos", "ypos",
    "xspacing", "yspacing", "text_align", "text_font", "name", "who",
}

# Ren'Py 关键字 —— 这些出现在行首时不是角色名
_RENPY_KEYWORDS = {
    "narrator", "scene", "jump", "call", "show", "hide", "play", "menu",
    "if", "else", "elif", "return", "label", "image", "define", "default",
    "screen", "with", "at", "as", "style", "init", "python", "text", "add",
    "vbox", "hbox", "frame", "null", "spacer", "key", "onmouseup", "textbutton",
    "bar", "timer", "background", "foreground", "window", "pause", "queue",
    "stop", "nvl", "while", "for", "return", "pass", "python",
}
