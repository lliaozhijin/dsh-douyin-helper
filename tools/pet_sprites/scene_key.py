"""非绿幕（静态浅色场景背景）视频抠像：动漫描边闭合区域 + 颜色判别 + GrabCut 精修。"""
import numpy as np, cv2
from scipy import ndimage

def outline_mask(img):
    a = img.astype(np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    luma = (r * 299 + g * 587 + b * 114) // 1000
    return luma < 115

def greenish(img):
    a = img.astype(np.int16)
    return a[..., 1] - np.maximum(a[..., 0], a[..., 2])

def initial(img):
    h, w = img.shape[:2]
    dark = outline_mask(img)
    dark = ndimage.binary_dilation(dark, iterations=1)
    free = ~dark
    lab, n = ndimage.label(free)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    bg = np.isin(lab, border[border > 0])
    gr = greenish(img)
    # 封闭区域：整体偏绿的算背景（手臂和身体之间的空隙）
    means = ndimage.mean(gr, lab, range(1, n + 1))
    pocket = np.zeros(n + 1, bool)
    pocket[1:] = np.array(means) > 10
    bg |= pocket[lab]
    fg = ~bg
    return fg
