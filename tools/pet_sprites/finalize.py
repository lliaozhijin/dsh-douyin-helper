"""PNG 精灵图 → WebP（画质 92，肉眼无差别，体积约 1/4），并把每个动作的播放方案写进 manifest.json。"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image

# 播放方案（帧号都是 12fps 下的）：
#   start/end  正放的区间；back 正放完再倒放回去的区间 [从, 到]（倒放到“到”时姿势和站立一致）；
#   loop       按住拖动时循环的区间（intro 先放一遍开头）；fade_in/fade_out 和站立之间淡入淡出几帧
PLANS = {
    "stand":    {"loop": [0, 61]},
    "pat":      {"start": 0, "end": 61, "back": [25, 3], "xfade": 2},
    "struggle": {"intro": [0, 22], "loop": [23, 50], "fade_out": 6},
    "balloon":  {"start": 0, "end": 121, "fade_in": 4, "fade_out": 6},
    "cat":      {"start": 0, "end": 121, "fade_out": 6},
    "sleep":    {"start": 0, "end": 121, "fade_out": 8},
    "wave":     {"start": 0, "end": 61, "fade_out": 3},
    "listen":   {"start": 46, "end": 121, "back": [77, 50], "fade_in": 3, "fade_out": 3, "xfade": 1},
    "computer": {"start": 0, "end": 61, "back": [27, 7], "xfade": 1},
}


def main(src: Path, dst: Path):
    dst.mkdir(parents=True, exist_ok=True)
    m = json.loads((src / "manifest.json").read_text("utf-8"))
    for aid, e in m["actions"].items():
        im = Image.open(src / e["file"])
        name = f"{aid}.webp"
        im.save(dst / name, "WEBP", quality=92, method=6, alpha_quality=100)
        e["file"] = name
        e["plan"] = PLANS[aid]
    # 脚底中心（画布坐标）：站立第一帧最下面不透明像素那一行的中点
    st = m["actions"]["stand"]
    w, h = st["cell"]
    f = np.asarray(Image.open(src / "stand.png").crop((0, 0, w, h)))[..., 3]
    ys = np.where(f.max(1) > 128)[0]
    xs = np.where(f[ys[-1] - 6:ys[-1] + 1].max(0) > 128)[0]
    m["foot"] = [int(st["offset"][0] + (xs[0] + xs[-1]) / 2), int(st["offset"][1] + ys[-1])]
    top = np.where(f.max(1) > 128)[0][0]
    m["height"] = int(ys[-1] - top)
    m["source"] = "桌宠动作/*.mp4，tool/make_sprites.py 生成"
    (dst / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps({k: m[k] for k in ("foot", "height", "canvas", "fps")}))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
