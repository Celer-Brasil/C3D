#!/usr/bin/env python3
"""Gera os SVGs das casas (40, 30 e 26 px) e o ícone do Campo Minado.

    python3 tools/make_sprites.py            # escreve em sprites/ e icon.svg, na raiz do projeto

Os três tamanhos existem porque a S31 desenha as texturas no tamanho natural: uma
casa de 26 ou 30 px não pode usar a arte de 40 px reduzida (escala fracionária deixa
artefatos no APP1). Cada casa leva 1 px da cor do tabuleiro em volta, por isso as
casas parecem separadas sem precisar de transparência.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BOARD = "#101a28"      # fundo do tabuleiro e margem das casas
HIDDEN_TOP = "#3f6f9d"
HIDDEN_BOTTOM = "#274a70"
HIDDEN_LIGHT = "#5f93c4"
HIDDEN_SHADE = "#1d3654"
OPEN = "#1b2942"
OPEN_EDGE = "#0f1a2c"
MINE_BG = "#6b2a4a"
HIT_BG = "#e04a6a"
INK = "#0f1a2b"        # haste da bandeira
FLAG = "#ff5347"
MINE = "#111a2b"
GLINT = "#ffffff"
NUMBER = ["#4aa3ff", "#46d465", "#ff5c57", "#b98cf5", "#ffb340", "#3fd0dc", "#f2f5fa", "#9aa8bd"]

# Dígitos em traço único, numa caixa de 10 x 14 (y para baixo).
DIGIT = {
    1: "M2.2 3.5 L5 0.9 V13.1 M2.6 13.1 H7.4",
    2: "M1.3 3.6 Q1.3 0.9 5 0.9 Q8.7 0.9 8.7 3.9 Q8.7 6.3 6.1 8.5 L1.3 13.1 H8.7",
    3: "M1.5 1.7 Q3.2 0.7 5 0.9 Q8.7 1 8.6 3.9 Q8.5 6.6 5 6.7 Q8.7 6.8 8.7 9.9 Q8.7 13.1 5 13.1 Q2.5 13.1 1.3 11.9",
    4: "M7.6 13.1 V0.9 L1 9.4 H9.1",
    5: "M8.4 0.9 H2.3 L1.8 6.5 Q3.7 5.4 5.7 5.7 Q8.7 6.2 8.7 9.7 Q8.7 13.1 5 13.1 Q2.5 13.1 1.3 11.7",
    6: "M8.2 1.9 Q6.8 0.7 5.2 0.9 Q1.5 1.5 1.3 7.6 Q1.3 13.1 5 13.1 Q8.7 13.1 8.7 9.8 Q8.7 6.5 5 6.5 Q2.6 6.5 1.4 8.7",
    7: "M1.3 0.9 H8.7 L4.3 13.1",
    8: "M5 6.7 Q1.4 6.5 1.4 3.8 Q1.4 0.9 5 0.9 Q8.6 0.9 8.6 3.8 Q8.6 6.5 5 6.7 Q1.1 6.9 1.1 10 Q1.1 13.1 5 13.1 Q8.9 13.1 8.9 10 Q8.9 6.9 5 6.7 Z",
}


def svg(size, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
            f'viewBox="0 0 {size} {size}">\n{body}</svg>\n')


def rect(x, y, w, h, fill, rx=0):
    r = f' rx="{rx}"' if rx else ""
    return f'  <rect x="{x}" y="{y}" width="{w}" height="{h}"{r} fill="{fill}"/>\n'


def hidden_body(s, uid):
    r = round(s * 0.16)
    k = s / 40.0
    body = rect(0, 0, s, s, BOARD)
    body += (f'  <rect x="1" y="1" width="{s - 2}" height="{s - 2}" rx="{r}" fill="url(#h{uid})"/>\n')
    body += rect(3, 2, s - 6, 2, HIDDEN_LIGHT, 1)
    body += rect(3, s - 4, s - 6, 2, HIDDEN_SHADE, 1)
    defs = (f'  <defs><linearGradient id="h{uid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{HIDDEN_TOP}"/><stop offset="1" stop-color="{HIDDEN_BOTTOM}"/>'
            f'</linearGradient></defs>\n')
    return defs, body, k


def open_body(s):
    r = round(s * 0.16)
    body = rect(0, 0, s, s, BOARD)
    body += rect(1, 1, s - 2, s - 2, OPEN, r)
    body += rect(1 + r, 2, s - 2 - 2 * r, 1, OPEN_EDGE)
    return body


def flag_glyph(k):
    body = rect(17 * k, 9 * k, 2.4 * k, 24 * k, INK, 1)
    body += (f'  <path d="M{19.4 * k:.1f} {9 * k:.1f} L{33 * k:.1f} {14.5 * k:.1f} L{19.4 * k:.1f} {20 * k:.1f} Z" '
             f'fill="{FLAG}"/>\n')
    body += rect(12 * k, 30 * k, 12.4 * k, 3 * k, INK, 1)
    return body


def mine_glyph(s):
    c = s / 2.0
    ball = s * 0.21
    spike = s * 0.36
    width = s * 0.075
    d = spike * 0.7071
    body = (f'  <path d="M{c - spike:.1f} {c:.1f} H{c + spike:.1f} M{c:.1f} {c - spike:.1f} V{c + spike:.1f} '
            f'M{c - d:.1f} {c - d:.1f} L{c + d:.1f} {c + d:.1f} M{c + d:.1f} {c - d:.1f} L{c - d:.1f} {c + d:.1f}" '
            f'stroke="{MINE}" stroke-width="{width:.1f}" stroke-linecap="round"/>\n')
    body += f'  <circle cx="{c:.1f}" cy="{c:.1f}" r="{ball:.1f}" fill="{MINE}"/>\n'
    body += f'  <circle cx="{c - ball * 0.42:.1f}" cy="{c - ball * 0.42:.1f}" r="{ball * 0.26:.1f}" fill="{GLINT}"/>\n'
    return body


def number_body(s, n):
    body = open_body(s)
    h = s * 0.56
    w = h * 10.0 / 14.0
    stroke = s * 0.14
    x = (s - w) / 2.0
    y = (s - h) / 2.0
    scale = h / 14.0
    body += (f'  <path d="{DIGIT[n]}" transform="translate({x:.2f} {y:.2f}) scale({scale:.4f})" '
             f'fill="none" stroke="{NUMBER[n - 1]}" stroke-width="{14.0 * stroke / h:.3f}" '
             f'stroke-linecap="round" stroke-linejoin="round"/>\n')
    return body


def tile(s, name):
    uid = f"{name}{s}"
    if name == "hidden":
        defs, body, _ = hidden_body(s, uid)
        return svg(s, defs + body)
    if name == "safe":
        return svg(s, open_body(s))
    if name == "flag":
        defs, body, k = hidden_body(s, uid)
        return svg(s, defs + body + flag_glyph(k))
    if name in ("mine", "mine-hit"):
        r = round(s * 0.16)
        body = rect(0, 0, s, s, BOARD)
        body += rect(1, 1, s - 2, s - 2, MINE_BG if name == "mine" else HIT_BG, r)
        return svg(s, body + mine_glyph(s))
    return svg(s, number_body(s, int(name[1:])))


def icon():
    """Ícone 128 x 128: um campo 3 x 3 com uma mina, uma bandeira e um 1."""
    k = 0.8  # cada casa do ícone mede 32 px: 40 px x 0.8
    defs, hidden, _ = hidden_body(40, "icon")
    hidden = hidden.replace(rect(0, 0, 40, 40, BOARD), "")
    out = '  <defs><clipPath id="c"><rect width="128" height="128" rx="28"/></clipPath>' \
          '<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b3150"/>' \
          '<stop offset="1" stop-color="#101c30"/></linearGradient>' + defs.split("<defs>")[1].split("</defs>")[0] + '</defs>\n'
    out += '  <g clip-path="url(#c)">\n'
    out += '  <rect width="128" height="128" fill="url(#bg)"/>\n'
    for row in range(3):
        for col in range(3):
            kind = (row, col)
            if kind == (1, 1):
                piece = open_body(40) + mine_glyph(40)
            elif kind == (0, 2):
                piece = hidden + flag_glyph(1.0)
            elif kind == (2, 0):
                piece = number_body(40, 1)
            else:
                piece = hidden
            piece = piece.replace(rect(0, 0, 40, 40, BOARD), "")
            x, y = 14 + col * 36, 14 + row * 36
            out += f'  <g transform="translate({x} {y}) scale({k})">\n{piece}  </g>\n'
    out += '  </g>\n'
    return svg(128, out)


def main():
    names = ["hidden", "safe", "flag", "mine", "mine-hit"] + [f"n{i}" for i in range(1, 9)]
    for s in (40, 30, 26):
        for name in names:
            (ROOT / "sprites" / f"{name}-{s}.svg").write_text(tile(s, name), encoding="utf-8")
    (ROOT / "icon.svg").write_text(icon(), encoding="utf-8")
    print(f"{len(names) * 3} casas em sprites/ e icon.svg")


if __name__ == "__main__":
    main()
