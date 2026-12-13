# 方言注解开关：游戏中按 D 键显示/隐藏河南话释义。
#
# 这是本项目对非河南玩家的核心友好功能，也是传播时的梗点来源。
# 释义文本来自剧本里每句台词的 dialect_note 字段。

default dialect_note_visible = True

init -5 python:
    config.keymap["toggle_dialect_note"] = ["d", "K_d"]
    config.keymap["dialect_note_toggle"] = ["d", "K_d"]


## 在 say 台词下方显示注解。
## Ren'Py 的 say 语句里，紧跟其后的第二个字符串会被当作同一句话的延续，
## 这里用它承载方言释义。
style say_text:
    size 30
    color "#F2F2F2"

style narrator_text:
    size 28
    color "#B8C4CC"

style ctc:
    size 28
    color "#F2F2F2"

## 注解文字用更淡的颜色和更小的字号，视觉上属于附属信息
style dialect_note_text:
    size 22
    color "#8FA8B8"


## 方言注解显示开关的设置项
screen _dialect_note_setting():
    textbutton _("方言注解 [D]"):
        action ToggleVariable("dialect_note_visible")
        selected not dialect_note_visible
