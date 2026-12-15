# 团队协作指南

给策划、编剧、美术、音频同学看的。**你不需要碰 Python。**

---

## 核心原则

**所有内容都是数据文件，不是代码。**

| 你负责 | 你改的文件 | 改完跑什么 |
|---|---|---|
| 编剧 | `game_data/script/chXX.json` | `python -m tools.validate` |
| 策划（角色/数值）| `game_data/cast.json` | 同上 |
| 美术 | `renpy/game/images/` | 核对 `game_data/expressions.json` 的文件名 |
| 音频 | `renpy/game/audio/` | 按下方目录规范 |

改完提交（commit + push），GitHub Actions 会自动跑校验。**红了就合并不了，这是故意的。**

> **重要**：立绘与背景（`*.png` / `*.jpg`）已在 `.gitignore` 里排除，
> 素材请走**共享网盘**同步，不要提交到 Git。
> 程序跑 `python -m tools.placeholder` 会生成占位色块图，让没素材时也能跑通游戏。

---

## 给编剧：怎么写剧本

剧本在 `game_data/script.json`。最小示例：

```json
{
  "kind": "say",
  "id": "ch01_n043",
  "speaker": "zhang_wei",
  "text": "喝啥？",
  "dialect_note": "喝啥 = 喝什么，河南话省略语气词"
}
```

### 字段说明

| 字段 | 必填 | 说明 |
|---|---|---|
| `kind` | ✅ | 节点类型，见下表 |
| `id` | ✅ | 全局唯一。建议 `章节_序号`，如 `ch01_n043` |
| `speaker` | say 必填 | 角色 id，或 `"narrator"` 表示旁白 |
| `text` | say 必填 | 台词正文 |
| `dialect_note` | 选填 | **方言的普通话解释**。玩家按 `D` 键能开关 |
| `expression` | 选填 | 说话时的表情，不填用默认 |
| `position` | 选填 | 立绘位置 |

### 节点类型速查

```
say      一句台词
choice   一组选项
set      修改数值
branch   按条件跳转到不同地方
stage    换背景/换音乐/显示隐藏立绘
jump     无条件跳转
ending   结局
comment  注释（不影响运行）
```

### 选项怎么写

```json
{
  "kind": "choice",
  "id": "ch01_n045",
  "choices": [
    { "text": "一碗胡辣汤，多加辣", "target": "ch01_zhang_a" },
    {
      "text": "「你这店还在啊，我小时候常来。」",
      "target": "ch01_zhang_b",
      "condition": "affection(\"zhang_wei\") >= 1",
      "hint": "他会想起你"
    }
  ]
}
```

- `hint` 是给玩家看的灰色提示 —— **写代价，不要写正确答案**
- `condition` 决定这个选项是否出现

### 条件怎么写

```
affection("zhang_wei") >= 3     某个人的好感度够 3
affection >= 5                   总好感度够 5
flag("met_in_garage")           某个标记为真
not flag("angry")               某个标记为假
var("day") == 2                 某个普通变量等于 2
```

### 改数值怎么写

```json
{ "kind": "set", "id": "ch01_x1", "var": "affection.zhang_wei", "value": 1 }
{ "kind": "set", "id": "ch01_x2", "var": "flag.called_sun_yao", "value": true }
{ "kind": "set", "id": "ch01_x3", "var": "day", "value": 2 }
```

⚠️ **不要写 `var.day`**，多了前缀会导致条件永远不成立。

### 三个常见错误

1. **`target` 指向不存在的节点** —— 校验器会报错，`id` 抄错一个字符就会
2. **角色 id 拼错** —— 必须和 `cast.json` 里完全一致
3. **所有选项都有条件且都不满足** —— 玩家会卡住，校验器会报错

---

## 给美术：交付规范

### 立绘

按 `game_data/expressions.json` 的规定命名：

```
renpy/game/images/zhang_wei/normal.png
renpy/game/images/zhang_wei/smile.png
renpy/game/images/zhang_wei/sad.png
renpy/game/images/zhang_wei/angry.png
```

**要求**
- 格式 PNG（需要透明通道）
- 尺寸统一（建议 1200×1600 半身，或按引擎需要统一）
- 每位角色**至少 4 种表情**：normal / smile / sad / angry
- 热门角色建议 8 种以上

**注意**：表情名必须和 `expressions.json` 里完全一致，改名要两边同时改。

### 背景

```
renpy/game/images/backgrounds/hulatang_shop.jpg
```

- 格式 JPG（无透明通道，体积小）
- 尺寸 1920×1080
- 命名和 `backgrounds.json` 里的 `name` 对应

### 版权红线

- **必须自制或使用明确可商用的素材**。网上找的图、"免费"素材站的图都不安全
- AI 生成的立绘可以用，但**必须在 Steam 内容调查里申报**，且要确认工具的商业授权条款

---

## 给音频：交付规范

```
renpy/game/audio/voice/{角色id}/{表情}.wav    语音
renpy/game/audio/bgm/{名称}.ogg               背景音乐
renpy/game/audio/sfx/{名称}.ogg                音效
```

**要求**
- 语音：WAV 或 OGG，22.05kHz 以上，单声道
- 背景音乐/音效：OGG 格式（体积小）
- 命名与剧本里的引用一致

### 配音的坑

**配音一旦开始就是负债。** 每加一句台词都要重录，剧本改一版就要重录一遍。

建议流程：
1. **先定稿剧本**（用 `playtest` 确认所有结局可达）
2. 再排配音
3. 留出改稿缓冲

---

## 版本管理（Git）该怎么做

### 分支

- `main` —— 随时可运行的版本
- `feature/xxx` —— 各自的功能分支，做完合并

**不要直接在 `main` 上改。** CI 必须绿才能合并。

### 提交信息

```
[剧本] ch01 补完胡辣汤铺场景
[美术] zhang_wei 增加 annoyed 表情
[引擎] 修复导出器关键字粘连问题
[数值] zhang_wei 好感度 +1 → +2
```

前缀让所有人一眼看出改了什么。中文完全没问题。

### 冲突

`game_data/script.json` 是**单文件**，多人同时改一定冲突。

**解决办法**：剧本已按章节拆分成多个文件（`game_data/script/ch01.json`、`ch02.json`…），
加载器会自动读取该目录下所有 `*.json` 并合并。**不同章节改不同文件，不会冲突。**
同一章节内多人同时改仍会冲突 —— 建议一章只由一人主笔，其他人提意见。

---

## 常见问题

**Q：我改坏了，怎么回滚？**
GitHub 上找到你的提交，点 `Revert` 生成一个反向提交，或者本地 `git revert <commit>`。

**Q：校验器报"结局不可达"怎么办？**
说明这个结局没有任何路径能走到 —— 要么是跳转写错了，要么是这个结局确实是废稿。

**Q：为什么不能随便改 `engine_core/`？**
里面是引擎核心，改动会影响所有人。**改之前先在群里说一声**，并跑一遍
`python -m tools.test`（16 项测试）。

**Q：方言注解要不要每句都写？**
不必。只给**非河南玩家看不懂的**词写。普通词汇不用写。

**Q：`playtest` 报告里"选项热点"是什么意思？**
指被选择次数最多的目标节点。如果某个选项占了绝大多数，说明其他选项没吸引力，
需要调整选项文案或条件。
