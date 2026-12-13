"""数据模型：河南方言乙女游戏的核心数据结构。

设计原则（决定了整个项目的返工成本）：
1. 剧情 / 立绘 / 语音 全部是**数据**，不是代码。编剧改 JSON，美术改资源表，程序只维护引擎。
2. 方言是本项目的一等公民，不是"梗"——每句台词可携带 dialect 标注与普通话释义。
3. 引擎不假设你用的是 Ren'Py；Ren'Py 只是当前落地目标（见 docs/adr-001-engine.md）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Position(str, Enum):
    """立绘站位。左右各 3 档，中 2 档，足够表达演出层次。"""

    FAR_LEFT = "far_left"
    LEFT = "left"
    NEAR_LEFT = "near_left"
    CENTER = "center"
    NEAR_RIGHT = "near_right"
    RIGHT = "right"
    FAR_RIGHT = "far_right"


class Transition(str, Enum):
    """转场效果。剧本里写字符串即可，引擎负责映射到 Ren'Py 的 dissolve/fade 等。"""

    NONE = "none"
    FADE = "fade"
    DISSOLVE = "dissolve"
    PIXELATE = "pixelate"


@dataclass(frozen=True)
class CastMember:
    """一个可出场角色。

    主控（玩家）也在这里，但 is_protagonist=True —— 这样她同样可以有立绘、
    同样出现在舞台图鉴里，主控与其他角色的立绘规格保持一致。
    """

    id: str
    name: str
    is_protagonist: bool = False
    is_route: bool = False  # 是否为可攻略路线角色（3 男主 = True）
    color: str = "#FFFFFF"  # 姓名框 / 立绘底色，十六进制
    default_expression: str = "normal"
    voice_dir: str | None = None  # 语音目录名，缺省则用 id
    bio: str = ""


@dataclass(frozen=True)
class Expression:
    """同一角色的不同表情。美术按 {char_id}/{expression}.png 交付。"""

    char_id: str
    name: str
    filename: str


@dataclass(frozen=True)
class Background:
    """场景背景。美术按 backgrounds/{name}.jpg 交付（无透明通道用 jpg）。"""

    name: str
    filename: str
    ambience: str | None = None  # 环境音文件名


@dataclass(frozen=True)
class Line:
    """一句台词。

    dialect_note 是本项目的差异化核心：存"这句里的方言是什么意思"。
    玩家可开关方言注解 —— 这是非河南玩家的救命功能，也是传播时的梗点。
    """

    speaker: str  # CastMember.id，或 "narrator"
    text: str
    dialect_note: str | None = None
    voice: str | None = None  # 语音文件名，缺省则自动推导
    expression: str | None = None
    position: Position | None = None  # 仅在说话同时需要移动立绘时使用


@dataclass(frozen=True)
class Choice:
    """选项。乙女游戏的心跳所在。"""

    text: str
    target: str  # 目标节点 id
    condition: str | None = None  # 表达式表达式，如 "affection >= 3"
    hint: str | None = None  # 灰色提示语


@dataclass(frozen=True)
class Node:
    """剧本中的一个节点。

    kind 决定其余字段的语义：
      say      — 一句台词（speaker/text 有效）
      choice   — 一组选项（choices 有效）
      set      — 修改状态（var/  value 有效）
      branch   — 条件跳转（condition/target/fallback 有效）
      stage    — 舞台指令（立绘/背景/转场）
      jump     — 无条件跳转
      label    — 跳转锚点
      ending   — 结局
      comment  — 编剧注释，不参与运行
    """

    kind: str
    id: str
    text: str | None = None
    speaker: str | None = None
    dialect_note: str | None = None
    voice: str | None = None
    expression: str | None = None
    position: Position | None = None
    choices: tuple[Choice, ...] = ()
    var: str | None = None
    value: Any = None
    condition: str | None = None
    target: str | None = None
    fallback: str | None = None
    # stage 指令专用
    action: str | None = None  # show / hide / move / bg / music / transition
    char: str | None = None
    bg: str | None = None
    music: str | None = None
    fade_out: bool = False


@dataclass(frozen=True)
class Scene:
    """一个场景 = 一段连续剧本。跨场景的跳转构成流程图。"""

    id: str
    chapter: str
    title: str
    nodes: tuple[Node, ...]
    entry: str = ""  # 起始节点 id，缺省取第一个节点


@dataclass
class GameState:
    """运行时状态。

    affection 按角色 id 分开记：这是乙女游戏的根本结构，3 条路线互不污染，
    玩家在主线里对 A 的好感不会影响 B 的路线推进。
    """

    current_node: str = ""
    current_scene: str = ""
    affection: dict[str, int] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    vars: dict[str, Any] = field(default_factory=dict)
    seen_endings: set[str] = field(default_factory=set)
    history: list[str] = field(default_factory=list)

    def get_affection(self, char_id: str) -> int:
        return self.affection.get(char_id, 0)

    def add_affection(self, char_id: str, delta: int) -> None:
        self.affection[char_id] = self.get_affection(char_id) + delta

    def snapshot(self) -> dict[str, Any]:
        """存档序列化。字段名短，是为了压 JSON 体积（Steam 云存档有大小限制）。"""
        return {
            "n": self.current_node,
            "s": self.current_scene,
            "a": dict(self.affection),
            "f": sorted(self.flags),
            "v": self.vars,
            "e": sorted(self.seen_endings),
        }

    @classmethod
    def restore(cls, data: dict[str, Any]) -> "GameState":
        return cls(
            current_node=data.get("n", ""),
            current_scene=data.get("s", ""),
            affection=dict(data.get("a", {})),
            flags=set(data.get("f", [])),
            vars=dict(data.get("v", {})),
            seen_endings=set(data.get("e", [])),
        )
