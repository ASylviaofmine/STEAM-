# ============================================================
# 启动流程与主控（手写，不参与自动生成）
#
# 导出的每个场景会在自己的 .rpy 文件里生成一个同名 label，
# 例如 game_data/script/ch01.json → ch01_train.rpy → label ch01_train
# 这里负责把它们串起来。
# ============================================================

label start:
    $ renpy.block_rollback()
    $ game_vars_reset()

    scene black with fade

    call screen main_menu

    return


## 进入游戏：从第一章开始。
## 新增章节时在这里加一行 call。
label game_start:
    $ game_vars_reset()

    call ch01_train

    ## 回到主菜单，让玩家可以选别的路线重新开始
    $ main_menu = True
    return


## 结局后的处理：显示结局界面，然后回主菜单。
## 导出的 .rpy 在达成结局时会 jump 到这里。
label game_over:
    call screen ending_screen
    return
