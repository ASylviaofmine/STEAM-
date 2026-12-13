# 由 tools/export_renpy.py 自动生成 —— 但允许人工补充（生成器不覆盖已有文件）
#
# 【必做】字体：河南方言里有不少生僻字与口语字，必须用一款字形覆盖完整的字体。
#   1. 把 ttf 放到 game/fonts/ 目录
#   2. 取消下面两行注释并改成你的字体文件名
#   3. language 必须设为 "eastasian"，否则中文标点与断行会出问题
#
# init python:
#     gui.init(1920, 1080)
#
# init -20 python:
#     import os
#     _FONT = "fonts/SourceHanSansSC-Bold.otf"
#
# init:
#     define config.name = _("方言少女")
#     define gui.text_font = _FONT
#     define gui.name_text_font = _FONT
#     define gui.language = "eastasian"
#
#     ## 方言注解开关（Shift+D 切换）
#     define config.keymap["toggle_dialect_note"] = ["d", "K_d"]
#     default dialect_note_visible = True
#
#     ## Steam 集成占位：正式打包前必须替换成真实 AppID
#     define config.steam_appid = 0
#     define config.steam_root = ""
#
#     ## 成就定义（名字需与 Steamworks 后台一致）
#     define config.steam = {
#         "id": "henan_dialect_otome",
#         "achievements": {
#             "ACH_FIRST_ENDING": {
#                 "name": "初见结局",
#                 "description": "达成任意一个结局",
#             },
#         }
#     }
#
# init python:
#     def affection_add(char_id, delta):
#         """好感度变更。阈值统一在这里管理，改数值不用动剧本。"""
#         game_vars.setdefault("affection", {})
#         game_vars["affection"][char_id] = game_vars["affection"].get(char_id, 0) + delta
#         renpy.store.achievement_grant("ACH_FIRST_ENDING") if False else None
#
#     def affection_get(char_id):
#         return game_vars.get("affection", {}).get(char_id, 0)
#
#     def affection_total():
#         return sum(game_vars.get("affection", {}).values())
#
#     def flag_get(name):
#         return name in game_vars.get("flags", set())
#
#     def set_flag(name, value):
#         game_vars.setdefault("flags", set())
#         if value:
#             game_vars["flags"].add(name)
#         else:
#             game_vars["flags"].discard(name)
#
#     def var_get(name, default=None):
#         return game_vars.get(name, default)
#
#     def seen_ending(ending_id):
#         game_vars.setdefault("endings", set()).add(ending_id)
#         renpy.store.achievement_grant("ACH_FIRST_ENDING")
#
# screen ending_screen():
#     modal True
#     add Solid("#101010cc")
#     vbox:
#         spacing 20
#         align (0.5, 0.5)
#         text _("你走到了这里。") size 40 color "#FFFFFF"
#         text _("按空格或点击继续") size 22 color "#CCCCCC"
#     key " " action Return()
#     onmouseup action Return()
