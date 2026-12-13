# 河南方言乙女游戏 —— 底层框架

面向 Steam 上架的国产乙女（恋爱模拟）游戏。主控为女生，3 位可攻略男主 + 1 位女性配角。
核心差异化：**河南方言**。

---

## 0. 现在就能跑起来

```bash
cd engine_core
python -m tools.test        # 跑单元测试（16 项）
python -m tools.validate    # 校验剧本（CI 必跑）
python -m tools.playtest    # 穷举所有路径，报告结局覆盖率
python -m tools.export      # 生成 Ren'Py 脚本到 ../renpy/game/
```

零第三方依赖，Python 3.11+ 即可（开发用 3.13）。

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
│   │   └── renpy_export.py   #   导出器：JSON 剧本 → Ren'Py 脚本
│   └── tools/                #   命令行入口
│       ├── validate.py  export.py  playtest.py  test.py
│
├── game_data/                # 【团队改这里】全部是数据，不需要碰 Python
│   ├── cast.json             #   角色表
│   ├── expressions.json      #   表情表（美术交付规范）
│   ├── backgrounds.json      #   背景表
│   └── script.json           #   剧本正文
│
├── renpy/                    # Ren'Py 工程（导出产物 + 手写 UI）
│   └── game/
│       ├── 00_start.rpy      #   主菜单与启动流程（手写）
│       ├── 01_dialect.rpy    #   方言注解开关（手写）
│       ├── characters.rpy    #   自动生成
│       ├── options.rpy       #   自动生成（可手工补充，不覆盖）
│       └── chXX_*.rpy        #   自动生成
│
└── .github/workflows/ci.yml  # CI：测试 + 校验 + 试玩 + 导出
```

**分工边界**：编剧改 `game_data/`，美术改 `renpy/game/images/`，音频改 `renpy/game/audio/`，
只有你会碰 `engine_core/`。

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

## 4. 你接下来该做什么

### 第 1 周：把框架钉死

- [ ] 读 `docs/adr-001-engine.md`，确认引擎选型并跟队友同步
- [ ] 装 Ren'Py 8.6.2 SDK，跑通 `renpy/` 目录下的示例
- [ ] 在 `renpy/game/options.rpy` 里填中文字体（见该文件里的待办清单）
- [ ] 把 GitHub 仓库从 `STEAM-` 改名为 `henan-dialect-otome`
      （GitHub 会把中文名全转成 `-`，原名不可用）
- [ ] 邀请队友进仓库，设 `main` 分支保护：**CI 必须通过才能合并**

### 第 2 周：产出可玩的技术原型

- [ ] 按 `game_data/expressions.json` 的规范给美术交付一份"立绘交付清单"
- [ ] 用占位色块图（程序生成即可）先跑通完整演出层
- [ ] 实现方言注解开关的实际渲染（`01_dialect.rpy` 目前只有样式定义）
- [ ] 加存档/读档界面、CG 画廊（Steam 玩家很在意这个）
- [ ] 实现 Steam 成就触发（`achievement.grant()`）

### 第 3-4 周：内容管线 + Steam 准备

- [ ] 剧本扩到能覆盖 3 条路线各 1 个结局，跑 `playtest` 确认 100% 可达
- [ ] 注册 Steamworks 账号，付 $100（**这一步要 21-30 天才能解锁发售，必须最早启动**）
- [ ] 填 W-8BEN 税务表（选"非美国税务居民" + 勾选中美税收协定，预扣税从 30% 降到 10%）
- [ ] 准备商店页素材：胶囊图、5 张截图、预告片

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
