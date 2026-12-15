"""剧本加载与校验。

校验器是这个项目最重要的一个程序。团队 5 个人同时改剧本，编剧最容易犯的错是：
跳转到不存在的节点、引用了不存在的立绘表情、选项指向空目标。
这些错误在 Ren'Py 里表现为运行时崩溃（玩家看到的是"游戏卡住了"），
但在 CI 里表现为一行清晰的报错。**校验必须跑在 CI 上，不是在玩家手里。**
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .schema import (
    Background,
    CastMember,
    Choice,
    Expression,
    Line,
    Node,
    Position,
    Scene,
    Transition,
)


class ScriptError(Exception):
    """剧本校验失败。message 里必须带 file:line，编剧才改得动。"""


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _load_list(path: Path, key: str) -> list[dict[str, Any]]:
    """读取一个列表型数据文件。

    支持两种形态：
      [{"id": ...}, ...]                      —— 纯数组
      {"_comment": "...", "cast": [{...}]}    —— 带说明的对象，key 指定数据键
    """
    raw = _read_json(path)
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict) and key in raw:
        return raw[key]
    raise ScriptError(f"{path.name} 格式错误：既不是数组，也不含 '{key}' 键")


def _load_scenes(data_dir: Path) -> list[dict[str, Any]]:
    """读取剧本场景列表。

    支持两种布局：
      1. game_data/script.json        —— 全部场景在一个文件
      2. game_data/script/*.json      —— 按章节/任务拆成多个文件

    第 2 种是团队协作的推荐做法：多人同时改不同章节不会产生合并冲突。
    """
    single = data_dir / "script.json"
    if single.exists():
        return _load_list(single, "scenes")

    split_dir = data_dir / "script"
    if split_dir.is_dir():
        scenes: list[dict[str, Any]] = []
        for f in sorted(split_dir.glob("*.json")):
            scenes.extend(_load_list(f, "scenes"))
        if not scenes:
            raise ScriptError(f"{split_dir} 目录下没有找到任何场景")
        return scenes

    raise ScriptError(
        f"找不到剧本文件：既没有 {single}，也没有 {split_dir}/ 目录"
    )


class Project:
    """整个游戏项目的内存表示。

    一次性加载所有数据（对于乙女游戏体量完全够用），
    好处是校验阶段能拿到全局视图 —— 检查跨场景跳转、角色引用、结局可达性。
    """

    def __init__(self, root: Path):
        self.root = root
        self.cast: dict[str, CastMember] = {}
        self.expressions: dict[tuple[str, str], Expression] = {}
        self.backgrounds: dict[str, Background] = {}
        self.scenes: dict[str, Scene] = {}
        self.node_index: dict[str, Node] = {}  # node id -> Node（全局唯一）
        self.scene_of_node: dict[str, str] = {}  # node id -> scene id
        self.successor: dict[str, str] = {}  # node id -> 顺序后继节点 id

    # ---------- 加载 ----------

    @classmethod
    def load(cls, root: str | Path) -> "Project":
        root = Path(root)
        proj = cls(root)

        data_dir = root / "game_data"

        # 数据文件允许两种形态：纯数组，或 {"说明字段": ..., "数据键": [...]}。
        # 团队成员常需要在文件顶部写注释说明字段含义，这种形态更友好。
        for item in _load_list(data_dir / "cast.json", "cast"):
            m = CastMember(
                id=item["id"],
                name=item["name"],
                is_protagonist=item.get("is_protagonist", False),
                is_route=item.get("is_route", False),
                color=item.get("color", "#FFFFFF"),
                default_expression=item.get("default_expression", "normal"),
                voice_dir=item.get("voice_dir"),
                bio=item.get("bio", ""),
            )
            proj.cast[m.id] = m

        for item in _load_list(data_dir / "expressions.json", "expressions"):
            e = Expression(char_id=item["char_id"], name=item["name"], filename=item["filename"])
            proj.expressions[(e.char_id, e.name)] = e

        for item in _load_list(data_dir / "backgrounds.json", "backgrounds"):
            b = Background(
                name=item["name"],
                filename=item["filename"],
                ambience=item.get("ambience"),
            )
            proj.backgrounds[b.name] = b

        for scene_raw in _load_scenes(data_dir):
            nodes = tuple(_parse_node(n) for n in scene_raw.get("nodes", []))
            scene = Scene(
                id=scene_raw["id"],
                chapter=scene_raw.get("chapter", ""),
                title=scene_raw.get("title", ""),
                nodes=nodes,
                entry=_resolve_entry(scene_raw, nodes),
            )
            proj.scenes[scene.id] = scene
            for i, n in enumerate(scene.nodes):
                proj.node_index[n.id] = n
                proj.scene_of_node[n.id] = scene.id
                # 建立顺序后继索引：jump/branch/ending 会自行决定去向，不接顺序后继
                if n.kind not in {"jump", "branch", "ending"} and i + 1 < len(scene.nodes):
                    proj.successor[n.id] = scene.nodes[i + 1].id

        return proj

    def _load_scenes(self, data_dir: Path) -> list[dict[str, Any]]:
        """读取剧本。

        支持两种布局：
          1. game_data/script.json           —— 全部场景在一个文件
          2. game_data/script/*.json         —— 按章节/任务拆成多个文件

        第二种是团队协作的推荐做法：多人同时改不同章节不会冲突。
        """
        return _load_scenes(data_dir)

    def successor_of(self, node_id: str) -> str:
        """顺序后继节点 id；没有则返回空串。"""
        return self.successor.get(node_id, "")

    # ---------- 查询 ----------

    def node(self, node_id: str) -> Node:
        if node_id not in self.node_index:
            raise ScriptError(f"节点不存在: {node_id}")
        return self.node_index[node_id]

    def scene_of(self, node_id: str) -> str:
        return self.scene_of_node.get(node_id, "")

    def all_endings(self) -> list[Node]:
        return [n for n in self.node_index.values() if n.kind == "ending"]


def _resolve_entry(scene_raw: dict[str, Any], nodes: tuple) -> str:
    """确定场景入口节点。

    编剧通常不需要写 entry —— 默认就是第一个节点。
    但如果手写了，必须验证它确实存在，否则会在运行时才炸。
    """
    if not nodes:
        return ""
    explicit = scene_raw.get("entry")
    if not explicit:
        return nodes[0].id
    ids = {n.id for n in nodes}
    if explicit not in ids:
        raise ScriptError(
            f"场景 {scene_raw.get('id')} 的 entry '{explicit}' 不在本场景内。"
            f"可选值: {sorted(ids)[:5]}{'...' if len(ids) > 5 else ''}"
        )
    return explicit


def _parse_node(raw: dict[str, Any]) -> Node:
    choices = tuple(
        Choice(
            text=c["text"],
            target=c["target"],
            condition=c.get("condition"),
            hint=c.get("hint"),
        )
        for c in raw.get("choices", [])
    )
    position = raw.get("position")
    return Node(
        kind=raw["kind"],
        id=raw["id"],
        text=raw.get("text"),
        speaker=raw.get("speaker"),
        dialect_note=raw.get("dialect_note"),
        voice=raw.get("voice"),
        expression=raw.get("expression"),
        position=Position(position) if position else None,
        choices=choices,
        var=raw.get("var"),
        value=raw.get("value"),
        condition=raw.get("condition"),
        target=raw.get("target"),
        fallback=raw.get("fallback"),
        action=raw.get("action"),
        char=raw.get("char"),
        bg=raw.get("bg"),
        music=raw.get("music"),
        fade_out=raw.get("fade_out", False),
    )


class Validator:
    """静态校验器。返回错误列表，空列表代表通过。"""

    def __init__(self, project: Project):
        self.p = project
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def run(self) -> tuple[list[str], list[str]]:
        self._check_duplicates()
        self._check_scene_entry()
        self._check_variable_naming()
        self._check_node_references()
        self._check_cast_references()
        self._check_expression_references()
        self._check_ending_reachability()
        self._check_route_balance()
        return self.errors, self.warnings

    def _check_scene_entry(self) -> None:
        """检查场景入口是否会跳过前面的节点。

        剧本按数组顺序执行，入口指向第 N 个节点时，前 N-1 个节点就永远不会执行。
        典型症状：背景切换写在了入口之前，结果游戏一开始就是默认背景。
        """
        for scene in self.p.scenes.values():
            if not scene.entry or not scene.nodes:
                continue
            ids = [n.id for n in scene.nodes]
            if scene.entry not in ids:
                self.error(f"场景 {scene.id} 的入口节点不存在: {scene.entry}")
                continue
            idx = ids.index(scene.entry)
            if idx > 0:
                skipped = ids[:idx]
                self.warn(
                    f"场景 {scene.id} 的入口是第 {idx + 1} 个节点 "
                    f"({scene.entry})，前面的 {len(skipped)} 个节点会被跳过: "
                    f"{', '.join(skipped[:5])}{'...' if len(skipped) > 5 else ''}"
                )

    def _check_duplicates(self) -> None:
        seen: dict[str, str] = {}
        for scene in self.p.scenes.values():
            if scene.id in seen:
                self.error(f"场景 id 重复: {scene.id}")
            seen[scene.id] = scene.id
            local: dict[str, int] = {}
            for n in scene.nodes:
                local[n.id] = local.get(n.id, 0) + 1
            for nid, count in local.items():
                if count > 1:
                    self.error(f"场景 {scene.id} 内节点 id 重复: {nid} (出现 {count} 次)")

    def _check_variable_naming(self) -> None:
        """检查 set 节点的变量名是否符合规范。

        最常见的翻车写法是 "var.day"（多带一个 var. 前缀），
        结果是 condition 里的 var("day") 永远取不到值，条件永远为假。
        """
        for node in self.p.node_index.values():
            if node.kind != "set" or not node.var:
                continue
            if node.var.startswith("var."):
                self.error(
                    f"节点 {node.id} 的变量名 '{node.var}' 多了 'var.' 前缀，"
                    f"应写成 '{node.var[4:]}'"
                )
            if node.var.startswith("affection."):
                cid = node.var.split(".", 1)[1]
                if cid and cid not in self.p.cast:
                    self.error(f"节点 {node.id} 的好感度变量指向不存在的角色: {cid}")
            if node.var.startswith("flag.") and not isinstance(node.value, bool):
                self.warn(f"节点 {node.id} 的 flag 变量 '{node.var}' 的值不是布尔值")

    def _check_node_references(self) -> None:
        for node in self.p.node_index.values():
            targets: list[tuple[str, str]] = []
            if node.target:
                # 任何节点的 target 都必须有效 —— 不只是 jump/branch。
                # 否则一个写错的 target 会静默失效，玩家点了选项直接卡死。
                targets.append((node.target, "target"))
            if node.kind == "branch" and node.fallback:
                targets.append((node.fallback, "branch.fallback"))
            for c in node.choices:
                targets.append((c.target, "choice"))
            for tgt, why in targets:
                if tgt not in self.p.node_index:
                    self.error(f"节点 {node.id} 的 {why} 指向不存在的节点: {tgt}")

            # 非跳转节点却带 target，通常是写剧本时留下的手误
            if node.kind in {"say", "set", "stage", "comment"} and node.target:
                self.warn(
                    f"节点 {node.id} 是 {node.kind} 类型却带有 target 字段，"
                    f"该字段不会被执行（请改用 jump 节点）"
                )

    def _check_cast_references(self) -> None:
        for node in self.p.node_index.values():
            if node.kind == "say":
                if node.speaker != "narrator" and node.speaker not in self.p.cast:
                    self.error(f"节点 {node.id} 的说话人不在角色表: {node.speaker}")
                if node.speaker == "narrator" and node.dialect_note:
                    # 旁白的注解会被渲染成第二行台词，视觉上像多出一句话
                    self.warn(f"节点 {node.id} 是旁白，不应带 dialect_note")
            if node.kind == "stage" and node.action in {"show", "move"}:
                if node.char not in self.p.cast:
                    self.error(f"节点 {node.id} 的 stage 指令引用了不存在的角色: {node.char}")
            if node.kind == "stage" and node.action == "bg":
                if node.bg and node.bg not in self.p.backgrounds:
                    self.error(f"节点 {node.id} 引用了不存在的背景: {node.bg}")

    def _check_expression_references(self) -> None:
        for node in self.p.node_index.values():
            if node.kind == "say" and node.speaker in self.p.cast:
                expr = node.expression or self.p.cast[node.speaker].default_expression
                key = (node.speaker, expr)
                if key not in self.p.expressions:
                    self.warn(f"节点 {node.id} 表情未在 expressions.json 中登记: {node.speaker}/{expr}")
            for c in node.choices:
                if c.condition and "affection" in c.condition:
                    # 条件里引用了角色好感度，确认角色存在
                    for char_id in self.p.cast:
                        if char_id in c.condition and not self.p.cast[char_id].is_route:
                            self.warn(
                                f"节点 {node.id} 的选项条件引用了非路线角色 {char_id} 的好感度"
                            )

    def _check_ending_reachability(self) -> None:
        """从每个场景入口做可达性搜索。走不到的结局是死内容 —— 浪费编剧的心血。

        注意：剧本主要以「顺序推进」为主流写法（一个节点说完话自动接下一个），
        跳转只用在分支处。所以可达性必须同时跟随：
          1. 显式跳转（jump / branch / choice）
          2. 场景内的顺序后继节点
        漏掉第 2 条会把所有顺序剧本的结局都误报成不可达。
        """
        successor: dict[str, str] = {}
        for scene in self.p.scenes.values():
            for i, n in enumerate(scene.nodes):
                if n.kind in {"jump", "branch", "ending"}:
                    continue
                if i + 1 < len(scene.nodes):
                    successor[n.id] = scene.nodes[i + 1].id

        reachable: set[str] = set()
        stack = [s.entry for s in self.p.scenes.values() if s.entry]
        while stack:
            nid = stack.pop()
            if nid in reachable or nid not in self.p.node_index:
                continue
            reachable.add(nid)
            node = self.p.node_index[nid]
            for t in (node.target, node.fallback):
                if t:
                    stack.append(t)
            for c in node.choices:
                stack.append(c.target)
            nxt = successor.get(nid)
            if nxt:
                stack.append(nxt)

        for ending in self.p.all_endings():
            if ending.id not in reachable:
                self.warn(f"结局不可达（可能是废稿）: {ending.id}")

        for scene in self.p.scenes.values():
            if scene.entry and scene.entry not in reachable:
                self.error(f"场景 {scene.id} 的入口不可达: {scene.entry}")

    def _check_route_balance(self) -> None:
        """检查 3 条路线的好感度权重是否失衡。

        这是乙女游戏最容易翻车的地方：某一个角色因为剧本写得多，
        数值上碾压另外两个，导致另外两条线根本走不到。
        """
        route_ids = [c.id for c in self.p.cast.values() if c.is_route]
        if len(route_ids) < 2:
            return

        gains: dict[str, int] = {cid: 0 for cid in route_ids}
        counts: dict[str, int] = {cid: 0 for cid in route_ids}
        for node in self.p.node_index.values():
            if node.kind == "set" and node.var and node.var.startswith("affection."):
                char_id = node.var.split(".", 1)[1]
                if char_id in gains and isinstance(node.value, int):
                    gains[char_id] += node.value
            if node.kind == "say" and node.speaker in counts:
                counts[node.speaker] += 1

        if not any(gains.values()):
            return

        total = sum(gains.values()) or 1
        for cid in route_ids:
            share = gains[cid] / total
            if share > 0.55:
                self.warn(
                    f"路线 {cid} 的好感度权重占比 {share:.0%}，"
                    f"超过 55%，其他路线可能难以达成 —— 建议在 set 节点里重新分配"
                )
            if counts[cid] == 0:
                self.warn(f"路线角色 {cid} 在整个剧本里没有一句台词")
