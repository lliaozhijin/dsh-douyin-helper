import os

# 跑测试时绝不去动你电脑上真的剪映、鼠标和键盘（app/edit/desktop.py 的 available() 看这个）
os.environ.setdefault("AIW_NO_DESKTOP", "1")
