"""Bake VaelGo's Post Effect Stack grade into RGB565 cell corrections."""

import math

import numpy as np


def table(values):
    if len(values) != 4 or not all(math.isfinite(x) and 0 <= x <= 1 for x in values):
        raise ValueError("Parâmetros inválidos para a gradação Valley")
    contrast, vibrance, split, vignette = values
    # A 4:4:4 cell carries a signed correction, not a replacement colour.
    # Leave the 1:2:1 low bits intact. Clamp across the entire cell to avoid
    # a carry into another channel, including white and black.
    cells = np.indices((16, 16, 16)).reshape(3, -1).T
    stride = np.array([2, 4, 2])
    maximum = 16 * stride - 1
    center = cells * stride + (stride - 1) * 0.5
    color = (center / maximum) ** 2
    luma = (color @ [0.2126, 0.7152, 0.0722])[:, None]
    light = luma / (luma + 0.36)
    night = np.exp2(-26 * luma)
    gain = 1 + contrast * ((2 * light - 1) * (1 - night) + 1.45 * night)
    muted = (color.min(axis=1) / np.maximum(color.max(axis=1), 0.0001))[:, None]
    color += (color - luma) * (vibrance * muted)
    t = np.clip((light - 0.12) / 0.66, 0, 1)
    t = t * t * (3 - 2 * t)
    tone = (1 - t) * [-0.17, 0.035, 0.18] + t * [0.25, 0.07, -0.19]
    rgb = np.sqrt(np.clip(color * (1 + tone * split) * gain, 0, 1))
    delta = np.clip(np.rint(rgb * maximum - center), -cells * stride, (15 - cells) * stride)
    return ((delta.astype(int) @ [2048, 32, 1]) & 65535).tolist()


def code(levels):
    grades = {i: tuple(level[0].grade) for i, level in enumerate(levels) if level[0].grade}
    if not grades:
        return []
    cases = []
    for grade in dict.fromkeys(grades.values()):
        cases.extend(f"case {i}:" for i, params in grades.items() if params == grade)
        cases.append("{ static const uint16_t correction[] = {" + ",".join(map(str, table(grade))) + "};")
        cases.append(f"gdValley(row,l,r,y,s.w,s.h,correction,{float(grade[3])}f); return; }}")
    return [
        "#define C3D_COLOR_GRADE",
        "template<class State> static inline void gdGrade(const State& s,uint32_t* row,int l,int r,int y) {",
        "switch (s.scripts.level) {",
        *cases,
        "default: return; } }",
    ]
