# ============================================================
# 方言注解的显示实现
#
# 核心机制：Ren'Py 的 say 语句里，紧随其后的第二个字符串会被当作
# 同一句话的延续显示。我们用它承载方言释义。
#
# 但这里有个关键问题：Ren'Py 的 say 语句无法条件性地"不显示"第二行。
# 解决办法是用 Character 的 say_callback 或者自定义 dialogue 样式。
#
# 本文件采用的做法：定义一个自定义的 say screen，
# 通过修改 say_dialogue 的内容来注入注解。
# ============================================================

init python:
    def dialect_note_visible_now():
        """当前是否应显示方言注解。"""
        return renpy.store.dialect_note_visible


## Ren'Py 的 Character 支持 `ctc`（点击继续指示器）与 `who_color`。
## 这里给每个角色挂一个 say 回调，把注解塞进对话区。
##
## 实际做法：重写 say screen 的 dialogue 渲染逻辑。
## Ren'Py 8.x 中，say screen 使用 `say_dialogue` 样式显示角色说的话，
## 方言注解需要额外一行，因此用 `style say_dialogue` 的 `bottom_margin`
## 与独立的 text 语句配合。
##
## 简化且可靠的做法：在角色说话后，用一个额外的 say 语句显示注解。
## 导出器已经在做这件事（见 renpy_export.py 的 _node_to_rpy），
## 但需要按开关隐藏。

## 由于 say 语句是静态生成的（导出时已确定文本），
## 这里采用 Ren'Py 官方推荐的方式 —— 用 `extend` 与自定义 character 属性。

init -5 python:
    # 给每个角色挂上注解回调
    pass


## ------------------------------------------------------------
## 实际生效的实现
##
## 关键点：Ren'Py 的 `say` 语句支持 `attributes` 参数，
## 我们定义一个 "note" 属性，当且仅当注解可见时才加上。
## ------------------------------------------------------------
init python:
    def say_with_note(who, text, note=None):
        """带方言注解的台词。

        当 dialect_note_visible 为 False 时，只显示台词本身；
        为 True 时，紧跟一行淡色释义。
        """
        if note and renpy.store.dialect_note_visible:
            renpy.say(who, text, what=style.say_text)
            renpy.say(None, note, what=style.dialect_note_text)
        else:
            renpy.say(who, text, what=style.say_text)


## ------------------------------------------------------------
## 设置界面里的开关
##
## 放进 preferences 界面，让玩家在设置里也能改（不只是快捷键）。
## ------------------------------------------------------------
screen preferences():
    tag preferences
    modal True

    vbox:
        xalign 0.5
        yalign 0.5
        ysize 600
        spacing 14

        text _("设置")
            xalign 0.5
            size 36
            ysize 60

        null spacer 10

        # 显示设置
        hbox:
            xalign 0.5
            spacing 40
            text _("显示")
                yalign 0.5
                size 24
            text _("窗口")
                yalign 0.5
                size 24
            textbutton _("自动"):
                action Preference("display", "window", "auto")
                selected not _preference("display", "window")
            textbutton _("960x540"):
                action Preference("display", "window", "x540")
                selected _preference("display", "window") == "x540"
            textbutton _("1280x720"):
                action Preference("display", "window", "x720")
                selected _preference("display", "window") == "x720"

        # 方言注解开关
        hbox:
            xalign 0.5
            spacing 40
            text _("方言")
                yalign 0.5
                size 24
            text _("显示方言释义")
                yalign 0.5
                size 24
            textbutton _("开 [D]"):
                action ToggleVariable("dialect_note_visible")
                selected dialect_note_visible

        null spacer 10

        # 音频
        hbox:
            xalign 0.5
            spacing 40
            text _("音频")
                yalign 0.5
                size 24
            text _("主音量")
                yalign 0.5
                size 24
            bar value Preference("audio", "music/vol")
            text _("音乐")
                yalign 0.5
                size 24
            bar value Preference("audio", "music/sound")
            text _("音效")
                yalign 0.5
                size 24
            bar value Preference("audio", "sfx/sound")
            text _("语音")
                yalign 0.5
                size 24
            bar value Preference("audio", "voice/sound")

        textbutton _("返回"):
            action Return()
            xalign 0.5
            yalign 1.0
            xfill False
