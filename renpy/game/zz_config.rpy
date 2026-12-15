# ============================================================
# 手写运行时配置（不参与自动生成，导出器不会覆盖本文件）
#
# 【为什么拆成单独文件】
#   Ren'Py SDK 自带的 options.rpy 里全是默认配置。如果我们在自己的
#   options.rpy 里重定义，SDK 启动时会因重复定义报错。
#   所以本项目的约定是：
#     - 自动生成的文件：ch*.rpy / characters.rpy
#     - 手写配置的文件：zz_config.rpy（本文件），用 zz_ 前缀保证加载顺序靠后
#
# 【使用前必做】
#   1. 下载 Ren'Py 8.6.2 SDK，新建项目，把本目录下的 .rpy 文件拷进 game/
#   2. 把中文字体放进 game/fonts/ 目录（见下方 FONT 常量）
#   3. 填 Steam AppID（拿到 Steamworks 后台分配的 appid）
# ============================================================

init -20 python:
    import os

    # 中文字体。河南方言里有不少生僻字与口语字（如「恁」「妮儿」「嘞」），
    # 必须选字形覆盖完整的字体，否则台词会显示成方框。
    # 推荐：思源黑体 / 思源宋体（免费商用，OFL 授权）
    FONT = "fonts/SourceHanSansSC-Regular.otf"
    FONT_BOLD = "fonts/SourceHanSansSC-Bold.otf"


init:
    define config.name = _("方言少女")
    define config.version = "0.1.0"

    # 分辨率与字体
    define gui.init(1920, 1080)
    define gui.text_font = FONT
    define gui.name_text_font = FONT_BOLD
    define gui.interface_text_font = FONT
    define gui.title_font = FONT_BOLD

    # 【关键】语言设为 eastasian，否则中文标点与断行会出问题
    define gui.language = "eastasian"

    # 窗口初始为 1280x720，允许缩放
    define config.window = "auto"
    define config.window_show_transition = None

    # 存档与回滚
    define config.has_sound = True
    define config.has_music = True
    define config.has_voice = True
    define config.main_menu_music = None

    # 允许在设置里开启"跳过已读"
    define config.allow_skipping = True

    ## Steam 集成占位：正式打包前必须替换成 Steamworks 后台的真实 AppID
    define config.steam_appid = 0
    define config.steam_root = ""

    ## 成就定义。名字必须与 Steamworks 后台配置的 achievement API Name 完全一致。
    define config.steam = {
        "id": "henan_dialect_otome",
        "achievements": {
            "ACH_FIRST_ENDING": {
                "name": "初见结局",
                "description": "达成任意一个结局",
                "icon": "steam/achievements/first_ending.png",
            },
            "ACH_ALL_ENDINGS": {
                "name": "方言通",
                "description": "达成全部结局",
                "icon": "steam/achievements/all_endings.png",
            },
        },
    }


## ------------------------------------------------------------
## 状态管理
##
## 这些函数被自动导出的 .rpy 调用，**不要改函数名**。
## 变量的读取口径统一在这里，策划改数值不用碰剧本。
## ------------------------------------------------------------
init python:
    def game_vars_reset():
        """新开一局时重置全部状态。"""
        renpy.store.game_vars = {
            "affection": {},
            "flags": set(),
            "endings": set(),
            "day": 1,
        }

    def affection_add(char_id, delta):
        """好感度变更。delta 可正可负。"""
        game_vars.setdefault("affection", {})
        game_vars["affection"][char_id] = (
            game_vars["affection"].get(char_id, 0) + delta
        )

    def affection_get(char_id):
        """单个角色的好感度。"""
        return game_vars.get("affection", {}).get(char_id, 0)

    def affection_total():
        """全部角色好感度之和。用于"总好感度"型条件。"""
        return sum(game_vars.get("affection", {}).values())

    def flag_get(name):
        """布尔标记读取。"""
        return name in game_vars.get("flags", set())

    def set_flag(name, value):
        """布尔标记写入。"""
        game_vars.setdefault("flags", set())
        if value:
            game_vars["flags"].add(name)
        else:
            game_vars["flags"].discard(name)

    def var_get(name, default=None):
        """普通变量读取。"""
        return game_vars.get(name, default)

    def seen_ending(ending_id):
        """记录已达成的结局。"""
        game_vars.setdefault("endings", set()).add(ending_id)

        # 首次达成任意结局
        renpy.store.achievement_grant("ACH_FIRST_ENDING")

        # 全部结局达成（11 个，与 GDD 的结局结构一致）
        if len(game_vars["endings"]) >= 11:
            renpy.store.achievement_grant("ACH_ALL_ENDINGS")
