"""算出每个动作和站立之间怎么切换（写进 manifest 的 plan），不用叠化。

比较两帧有多像：放到同一张画布上缩小到 80×80，按预乘透明度的 RGBA 求平均差（×100）。
站立循环里相邻两帧本来就差 0.7 左右（最多 1.7），所以差得小于这个的两帧直接切过去看不出来。

写进 plan 的：
- enter：站立循环里哪些帧和这个动作的第一帧对得上（随机动作等站立放到这些帧再直接切进去；
          点击、拖动这种要马上响应的，对不上就用“转场”过渡）；
- exit：动作最后一帧和站立的哪一帧对得上（直接切回站立，从那一帧接着循环）；对不上是 null（用“转场”回站立）；
- jump：正放完跳到倒放开头（plan.back）的那一下是不是对得上（对不上中间加一个“转场”）。
用法：python tools/pet_sprites/transitions.py app/pet/sprites   （改写 manifest.json）；finalize.py 也会调用。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SMOOTH = 1.25      # 等站立放到对得上的帧再切进去：要求严一点（反正可以等）
CUT = 1.7          # 马上要切的（动作结束回站立、正放跳到倒放）：不超过站立循环里相邻两帧的最大差就行
SIDE = 80


def _frames(folder: Path, e: dict, size) -> np.ndarray:
    ox, oy = e["offset"]
    w, h = e["cell"]
    cols = e["cols"]
    out = []
    with Image.open(folder / e["file"]) as sheet:
        sheet = sheet.convert("RGBA")
        for i in range(e["frames"]):
            cell = sheet.crop(((i % cols) * w, (i // cols) * h, (i % cols) * w + w, (i // cols) * h + h))
            canvas = Image.new("RGBa", tuple(size), (0, 0, 0, 0))
            canvas.paste(cell.convert("RGBa"), (ox, oy))
            out.append(np.asarray(canvas.resize((SIDE, SIDE), Image.BOX), np.float32) / 255.0)
    return np.stack(out)


def diff(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.abs(a - b).mean() * 100)


def analyze(folder: Path, manifest: dict) -> dict:
    """返回 {动作: {"enter": [...], "exit": 帧号或 None, "jump": bool}}（站立没有）。"""
    size = manifest.get("canvas") or (400, 400)
    acts = manifest["actions"]
    stand = _frames(folder, acts["stand"], size)
    out = {}
    for aid, e in acts.items():
        if aid == "stand":
            continue
        p = e.get("plan") or {}
        fr = _frames(folder, e, size)
        n = len(fr)
        start = int(p["intro"][0]) if "intro" in p else int(p.get("start", 0))
        end = int(p.get("end", n - 1))
        last = int(p["back"][1]) if p.get("back") else end
        enter = [i for i in range(len(stand)) if diff(stand[i], fr[start]) < SMOOTH]
        d_exit = [diff(fr[last], s) for s in stand]
        j = int(np.argmin(d_exit))
        item = {"enter": enter, "exit": j if d_exit[j] < CUT else None}
        if p.get("back"):
            item["jump"] = diff(fr[end], fr[int(p["back"][0])]) < CUT
        out[aid] = item
    return out


def annotate(folder: Path) -> dict:
    path = folder / "manifest.json"
    man = json.loads(path.read_text("utf-8"))
    for aid, item in analyze(folder, man).items():
        plan = man["actions"][aid].setdefault("plan", {})
        for k in ("fade_in", "fade_out", "xfade"):        # 以前的叠化参数不要了
            plan.pop(k, None)
        plan.update(item)
    path.write_text(json.dumps(man, ensure_ascii=False, indent=1), "utf-8")
    return man


if __name__ == "__main__":
    m = annotate(Path(sys.argv[1] if len(sys.argv) > 1 else "app/pet/sprites"))
    for aid, e in m["actions"].items():
        p = e.get("plan") or {}
        print(aid, {k: p[k] for k in ("enter", "exit", "jump") if k in p})
