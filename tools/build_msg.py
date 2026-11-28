"""一键打包（build.bat）出错时打印给你看的提示。

为什么不直接在 build.bat 里 echo 中文：build.bat 是 UTF-8 的（开头 chcp 65001），cmd 用 goto 跳到文件末尾的
出错处理那几行以后，读带中文的行会读错位（cmd 自己的毛病）——2026-11-21 那次打包，“请把这个窗口往上翻，
截图里要包含……”这一行就被读成了半截，当成命令去执行，报“'�� 要包含' is not recognized……”。
所以 build.bat 里 goto 跳过去的那几行只用英文字母，中文提示由这里打印（Python 往控制台写中文不受代码页影响）。

用法：python tools\\build_msg.py test_fail | vcrt_fail | pip_mirror | fail
"""
from __future__ import annotations

import sys

MESSAGES = {
    "test_fail": ["", "[失败] 测试没有通过（或者测试进程中途崩溃了）。",
                  "请把这个窗口往上翻，截图里要包含 FAIL / ERROR 或 Windows fatal exception 那几行；",
                  "再把 data\\logs\\listen_check.txt 一起发给开发者。"],
    "vcrt_fail": ["", "[失败] 没能自动更新 Microsoft VC++ 运行库。",
                  "请手动下载安装：https://aka.ms/vs/17/release/vc_redist.x64.exe",
                  "装完以后（提示要重启就先重启电脑）再运行一次本脚本。"],
    "pip_mirror": ["", "安装依赖失败，改用清华镜像、不走代理再试一次..."],
    "fail": ["", "[失败] 上面的步骤出错了。请把这个窗口的内容截图发给开发者。"],
}


def main(argv: list[str]) -> int:
    kind = argv[1] if len(argv) > 1 else "fail"
    print("\n".join(MESSAGES.get(kind, MESSAGES["fail"])), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
