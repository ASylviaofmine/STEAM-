# ============================================================
# 手写界面层（不参与自动生成）
#
# 包含：主菜单、结局界面、方言注解开关、设置项
# ============================================================


## ------------------------------------------------------------
## 主菜单
## ------------------------------------------------------------
screen main_menu():
    tag menu
    modal True
    zorder 100

    add Solid("#101418")

    vbox:
        align (0.5, 0.42)
        spacing 24

        text _("方言少女"):
            size 64
            color "#F2E8D5"

        text _("河南方言 · 乙女游戏"):
            size 24
            color "#8FA8B8"

        null spacer 30

        textbutton _("开始游戏"):
            action Start()
            xalign 0.5

        textbutton _("读取存档"):
            action ShowMenu("load")
            xalign 0.5

        textbutton _("设置"):
            action ShowMenu("preferences")
            xalign 0.5

        textbutton _("退出"):
            action Quit()
            xalign 0.5

    null spacer 60

    vbox:
        align (0.5, 0.92)
        text _("主控：女生 · 3 位可攻略男主 · 方言注解可开关"):
            size 16
            color "#5A6B78"
            xalign 0.5


## ------------------------------------------------------------
## 结局界面
##
## 由自动导出的 .rpy 调用：call screen ending_screen
## ------------------------------------------------------------
screen ending_screen():
    modal True
    zorder 90

    add Solid("#101418ee")

    vbox:
        align (0.5, 0.5)
        spacing 26

        text _("你走到了这里"):
            size 20
            color "#8FA8B8"
            xalign 0.5

        text _("结局"):
            size 52
            color "#F2E8D5"
            xalign 0.5

        null spacer 20

        text _("按空格或点击返回主菜单"):
            size 20
            color "#8FA8B8"
            xalign 0.5

    key " " action Return()
    onmouseup action Return()


## ------------------------------------------------------------
## 方言注解开关
##
## 这是本项目对非河南玩家的核心友好功能。
## 按 D 键在游戏中切换释义显示。
## ------------------------------------------------------------
default dialect_note_visible = True

init -5 python:
    config.keymap["toggle_dialect_note"] = ["d", "K_d"]


screen _dialect_note_setting():
    textbutton _("方言注解显示 [D]"):
        action ToggleVariable("dialect_note_visible")
        selected not dialect_note_visible


## ------------------------------------------------------------
## 样式
##
## 旁白与角色台词要有视觉区分；方言注解用更淡的颜色和更小的字号，
## 让它看起来是"附属信息"而不是第二句台词。
## ------------------------------------------------------------
style say_text:
    size 30
    color "#F2F2F2"

style narrator_text:
    size 28
    color "#B8C4CC"

style ctc:
    size 28
    color "#F2F2F2"

style dialect_note_text:
    size 22
    color "#8FA8B8"

style say_dialogue:
    xalign 0.0
    xfill True
