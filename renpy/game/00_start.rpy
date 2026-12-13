# 主菜单与启动流程。
# 由 tools/export.py 生成 characters.rpy，本文件是手写部分（生成器不覆盖）。

label start:
    $ seen_endings = set()
    $ game_vars = {}

    scene black with fade

    call screen main_menu

    return


## 从主菜单进入游戏
label game_start:
    $ game_vars = {}
    $ game_vars["affection"] = {}
    $ game_vars["flags"] = set()
    $ game_vars["endings"] = set()

    # 章节入口。导出器为每个场景生成一个 label，
    # 这里按顺序串起来；新增章节时在这里加一行即可。
    call ch01_train

    return


## 结局后回到主菜单
label game_over:
    call screen ending_screen
    return
