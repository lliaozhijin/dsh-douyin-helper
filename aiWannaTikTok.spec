# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置：生成 dist\aiWannaTikTok\aiWannaTikTok.exe（文件夹模式，启动快，方便 Playwright 使用）
from PyInstaller.utils.hooks import collect_all

import json

datas = [("web", "web")]  # 界面
# 桌宠精灵图（“桌宠动作”绿幕视频抠出来的透明精灵图，tools/pet_sprites 生成）：manifest 里列到的才打包。
# 从 GitHub / npm 拿到的代码里没有精灵图本身，只有压缩包 app/pet/sprites/packed：先解开到 build\pet_sprites 再打包
import os
_man = json.load(open("app/pet/sprites/manifest.json", encoding="utf-8"))
_sheets = "app/pet/sprites"
if not all(os.path.isfile(f"{_sheets}/{a['file']}") for a in _man["actions"].values()):
    import sys
    from pathlib import Path
    sys.path.insert(0, os.getcwd())
    from app.pet.unpack import unpack as _unpack
    _sheets = str(_unpack(Path("build") / "pet_sprites", Path("app/pet/sprites"))).replace(os.sep, "/")
datas += [("app/pet/sprites/manifest.json", "app/pet/sprites")]
datas += [(f"{_sheets}/{a['file']}", "app/pet/sprites") for a in _man["actions"].values()]
binaries = []
hiddenimports = []
for pkg in ("webview", "playwright"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

import importlib.util
# 听视频声音（faster-whisper 和它的依赖）：装了就一起打包进去
# 给作品配音合成视频（imageio-ffmpeg 自带 ffmpeg 程序）：装了就一起打包进去
# “其他功能”下载视频 / 导出文案（yt-dlp 和解 YouTube 签名用的 yt-dlp-ejs 脚本）：装了就一起打包进去
# 剪映草稿（pyJianYingDraft 和它读素材信息用的 pymediainfo）、在剪映里认字（rapidocr_onnxruntime 和它自带的模型）
for pkg in ("onnxruntime", "faster_whisper", "ctranslate2", "av", "tokenizers", "huggingface_hub", "imageio_ffmpeg",
            "yt_dlp", "yt_dlp_ejs", "pyJianYingDraft", "pymediainfo", "rapidocr_onnxruntime"):
    if importlib.util.find_spec(pkg) is not None:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h

# 语音模型（tools/fetch_whisper.py 下载到 assets/models/whisper）：有就打进安装包，用户不用再下载
import os
_wdir = os.path.join("assets", "models", "whisper")
if os.path.isdir(_wdir):
    for _name in sorted(os.listdir(_wdir)):
        _m = os.path.join(_wdir, _name)
        if os.path.isfile(os.path.join(_m, "model.bin")):
            datas += [(os.path.join(_m, f), _m.replace(os.sep, "/")) for f in sorted(os.listdir(_m))
                      if os.path.isfile(os.path.join(_m, f))]

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="aiWannaTikTok",
    console=False,
    icon="assets/app.ico",
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="aiWannaTikTok")
