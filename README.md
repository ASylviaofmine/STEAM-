# 河南方言乙女游戏 —— 底层框架

面向 Steam 上架的国产乙女（恋爱模拟）游戏。主控为女生，3 位可攻略男主 + 1 位女性配角。
核心差异化：**河南方言**。

---

## 0. 现在就能跑起来

```bash
cd engine_core
python -m tools.test        # 跑单元测试（25 项）
python -m tools.validate    # 校验剧本（CI 必跑）
python -m tools.playtest    # 穷举所有路径，报告结局覆盖率
python -m tools.export      # 生成 Ren'Py 脚本到 ../renpy/game/
python -m tools.lint_rpy    # 检查导出后 .rpy 的引用完整性
```

零第三方依赖，Python 3.11+ 即可（开发用 3.13）。

> **为什么必须有 `lint_rpy`**：JSON 校验通过 ≠ 游戏能跑。
> 真正被 Ren'Py 加载的是导出后的 `.rpy`。v0.1 就因此漏掉了一个致命 bug ——
> 导出的 30+ 个 `jump` 全部指向不存在的 label，Ren'Py 启动即崩，而 JSON 校验器完全看不出来。
> 这个工具就是为了堵住这类漏洞。

---

## 1. 目录结构

```
henan-dialect-otome/
├── engine_core/              # 引擎核心（纯 Python，零依赖）
│   ├── dialect_vn/
│   │   ├── schema.py         #   数据模型：角色/台词/选项/状态
│   │   ├── loader.py         #   加载 + 静态校验器
│   │   ├── interpreter.py    #   运行时解释器
│   │   ├── playtest.py       #   穷举试玩 / 结局覆盖率
│   │   ├── rpy_lint.py       #   .rpy 引用完整性检查器
│   │   └── renpy_export.py   #   导出器：JSON 剧本 → Ren'Py 脚本
│   └── tools/                #   命令行入口
│       ├── validate.py  export.py  playtest.py  lint_rpy.py  test.py
│
├── game_data/                # 【团队改这里】全部是数据，不需要碰 Python
│   ├── cast.json             #   角色表
│   ├── expressions.json      #   表情表（美术交付规范）
│   ├── backgrounds.json      #   背景表
│   └── script/               #   剧本，按章节拆成 ch01.json / ch02.json ...
│
├── renpy/                    # Ren'Py 工程（导出产物 + 手写 UI）
│   └── game/
│       ├── 00_start.rpy      #   启动流程与主控（手写）
│       ├── zz_config.rpy     #   配置：字体 / 语言 / Steam / 状态函数（手写）
│       ├── zz_ui.rpy         #   主菜单 / 结局屏 / 样式（手写）
│       ├── zz_dialect.rpy    #   方言注解开关与实现（手写）
│       ├── characters.rpy    #   自动生成
│       └── chXX_*.rpy        #   自动生成
│
└── .github/workflows/ci.yml  # CI：测试 + 校验 + 试玩 + 导出 + 引用检查
```

**分工边界**：编剧改 `game_data/`，美术改 `renpy/game/images/`，音频改 `renpy/game/audio/`，
只有你会碰 `engine_core/`。

> **文件命名约定**：`zz_` 前缀 = 手写、长期维护、不参与自动生成；
> `ch*.rpy` / `characters.rpy` = 自动生成，**改了会被覆盖**。
> `zz_` 前缀还保证加载顺序靠后，能覆盖 Ren'Py SDK 自带的默认配置。

---

## 2. 数据格式

### 2.1 角色（`cast.json`）

```json
{
  "id": "zhang_wei",        // 英文唯一 id，脚本里引用
  "name": "张伟",            // 游戏内显示名
  "is_protagonist": false,  // 主控标记（只有一个 true）
  "is_route": true,         // 可攻略路线标记（3 位男主 true）
  "color": "#E8746A",       // 姓名框颜色
  "default_expression": "normal",
  "bio": "一句话人设"
}
```

### 2.2 剧本节点类型

| kind | 用途 | 关键字段 |
|---|---|---|
| `say` | 一句台词 | `speaker` `text` `dialect_note` `expression` `position` |
| `choice` | 选项组 | `choices[]`（各含 `text` `target` `condition` `hint`）|
| `set` | 改数值/标记 | `var` `value` |
| `branch` | 条件跳转 | `condition` `target` `fallback` |
| `stage` | 舞台指令 | `action`（show/hide/move/bg/music）`char` `position` `bg` `music` |
| `jump` | 无条件跳转 | `target` |
| `ending` | 结局 | `text`（结局名）`var`（结局描述）|
| `comment` | 编剧注释 | `text` |

**执行模型**：节点默认按书写顺序推进；`jump`/`branch`/`choice`/`ending` 自行决定去向。
`stage` 的 `position` 取值：`far_left` `left` `near_left` `center` `near_right` `right` `far_right`。

### 2.3 变量命名（写错会导致条件永远为假，校验器会拦截）

| 写法 | 含义 |
|---|---|
| `affection.<角色id>` | 好感度，整数（`set` 时为增量）|
| `flag.<名字>` | 布尔标记 |
| `day` 等普通名字 | 普通变量，任意值 |

⚠️ 不要写 `var.day` —— 多一个前缀会让 `var("day")` 永远取不到值。

### 2.4 条件表达式

```
affection >= 3                    总好感度
affection("zhang_wei") >= 3       单个角色好感度
flag("called_sun_yao")            标记检查
not flag("angry")                 取反
var("day") == 2                   普通变量比较
```

---

## 3. 关键设计决策

### 3.1 为什么引擎用 Ren'Py 而不是 Pygame 自研

见 `docs/adr-001-engine.md`。一句话版本：

- 乙女游戏 80% 的工作量是**演出层**（立绘切换、转场、文本框、存档、读档、
  历史记录、CG 画廊、成就），Ren'Py 这些全都开箱即用；
- 自研意味着你要用几个月写这些"没人会夸的基础设施"，而 Steam 审核
  只关心"游戏能不能正常跑起来"；
- Ren'Py 的脚本语言本身就是 Python 方言，`config.steam_appid`、
  `achievement.grant()`、`Steam Cloud` 都是官方支持的；
- Steam 上有**数千款** Ren'Py 游戏，其中不乏百万销量级作品；
- 中文支持好：字体放进去 + `style.default.language = "eastasian"` 即可。

**你的 Python 技能一点没浪费**——引擎层、CI、数据管线全是 Python，
Ren'Py 允许你直接写 Python 模块（`.py` 放进 `game/python/`）。

### 3.2 为什么数据与代码分离

团队 5 个人，4 个不写代码。如果剧本是 `.rpy` 代码，编剧每次改动都要找你；
如果是 JSON，编剧自己改，改完 CI 自动校验。

这一层的代价是多一次导出（`python -m tools.export`），换来的是：
**美术/编剧/音频可以完全并行工作，不会互相阻塞。**

### 3.3 方言是一等公民

每句台词可带 `dialect_note`（普通话释义），游戏中按 `D` 键开关。

这不只是贴标签。真实数据：

- 非河南玩家看不懂方言 = 直接流失
- 看得懂的玩家会截图分享 = 免费推广
- 《完蛋！我被美女包围了！》的成功证明：国产 + 真实感 + 非二次元的路线是成立的

---

## 4. 你作为程序，具体能做什么

框架已就位，下面是**只有你能做**的事，按优先级排。

### P0 —— 装 SDK，跑通第一次（本周）

| # | 任务 | 验收标准 |
|---|---|---|
| 1 | 装 Ren'Py 8.6.2 SDK，新建项目，把 `renpy/game/*.rpy` 拷进 `game/` | Ren'Py Launcher 能启动项目 |
| 2 | 放中文字体到 `game/fonts/`，改 `zz_config.rpy` 的 `FONT` | 屏幕上没有方框 |
| 3 | 跑一遍完整剧本 | 能看到胡辣汤铺那段，看到方言注解 |
| 4 | 按 `D` 键 | 注解能开关 |
| 5 | 用色块占位图代替立绘 | 没有立绘也不崩（当前会报缺图）|

> **第 5 步很重要**：现在 `characters.rpy` 引用的 19 张立绘都不存在，
> Ren'Py 会在 show 时报 image not found。写个脚本生成占位色块图即可。

### P1 —— 把引擎补到"能发布"（2-3 周）

| # | 任务 | 说明 |
|---|---|---|
| 6 | 存档/读档界面 | Ren'Py 内置，但要自定义成乙女风格 + 显示章节名与好感度 |
| 7 | CG 画廊 | 收集已看过的 CG，解锁式展示，Steam 玩家很在意 |
| 8 | 章节选择 | 达成结局后解锁新章节 |
| 9 | 好感度界面 | 让玩家看到三条线的进度条，乙女游戏的核心 UI |
| 10 | Steam 成就全量接入 | `achievement.grant()` 已接好，需补齐 11 个结局对应成就 |
| 11 | 音频系统 | BGM 循环/淡入淡出、环境音、音量分组 |
| 12 | 设置界面完善 | 文字速度、自动播放间隔、跳过未读开关 |

### P2 —— 提升可扩展性（3-4 周）

| # | 任务 | 说明 |
|---|---|---|
| 13 | 数据编辑器 | 做一个网页小工具，编剧可视化编辑好感度与分支，减少改 JSON 出错 |
| 14 | 台词统计报表 | 各角色台词数、各选项被选占比（本地埋点，帮你调数值）|
| 15 | 多语言预留 | `game_data/i18n/` 目录，为将来出英文版做准备 |
| 16 | 自动打包脚本 | 一条命令出 Windows 版可执行文件，供 Steam depot 上传 |

### 明确不归你管的

美术出图、音频制作、剧本创作、商店页文案、Steam 账号注册与税务填报。

**但有一件事你要替团队守住**：所有内容必须是数据、必须过 CI。
这是框架的价值所在，也是你不可替代的部分。

---

## 5. Steam 上架硬性时间线

**这几条是 Steam 平台规则，不可压缩。** 倒推你的开发排期：

| 事项 | 耗时 | 说明 |
|---|---|---|
| Steam Direct 申请费 | $100 | 收入满 $1,000 后退还 |
| 身份/税务/银行验证 | 15-30 天 | 外包给第三方审核，可能被打回重填 |
| 付费后到可发售 | 21 天 | 硬性等待 |
| "即将推出"页面上线 | ≥2 周 | 用来攒愿望单 |
| 商店页审核 | 1-5 天 | |
| 构建审核 | 1-5 天 | |

**关键路径**：如果你打算 2027 年 6 月毕业前上架，**Steamworks 注册和 $100 缴费必须在 2027 年 1 月前完成**，
否则光等待期就吃掉两个月。

中国个人开发者收款要点：
- 税务表选「非美国税务居民」+ 申报主体「个人」+ 勾选「中美税收协定优惠」，
  外国 TIN 填 18 位身份证号 → 预扣税率 30% → 10%
- 收款账户持有人姓名必须与身份验证姓名**完全一致**（一个字母都不能差）
- Steam 不支持人民币直接收款，需绑境外账户（国内银行 SWIFT 电汇 / PingPong / Payoneer）
- **不要用他人代收账户**，会被冻号

---

## 6. 常见坑

| 坑 | 后果 | 防线 |
|---|---|---|
| 跳转到不存在的节点 | 玩家点了选项游戏卡死 | `validate` + CI |
| 立绘文件名和表情表不一致 | 角色不显示 | `validate` 会警告 |
| 某条路线好感度权重过高 | 另外两条线根本走不到 | `validate` 警告 + `playtest` 覆盖率 |
| 结局不可达 | 写了半天玩家看不到 | `playtest` 穷举 |
| 方言字缺字 | 台词显示成方框 | 选字形覆盖完整的字体，上线前全文扫描 |
| AI 生成内容未申报 | Steam 审核不通过 | 内容调查如实填写（预生成 + 实时生成）|
| 用了第三方素材未授权 | 下架或版权纠纷 | 所有素材必须自制或用明确可商用授权 |
