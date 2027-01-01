"""Node-only reference for old ES5 canvas regression tests. Never installs or exports an app."""

import base64
import json
import math
import re
import shutil
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageChops, ImageFont
from platforms.godot import rules, script2d, report as compat_report
from platforms.godot.build2d import HERE, atlas, rgb
from platforms.godot.noderun import run_node


def compact_module(data, digits=6):
    """O require() da S31 recusa módulo acima de 256 KB. Os números saem com
    seis dígitos significativos (1 µm no metro) e cada lista numérica grande
    repetida, como a malha de colisão de cinco pistas iguais, vira uma
    variável só, citada pelo nome."""
    shared, index = [], {}

    def numeric(v):
        return (isinstance(v, list) and len(v) >= 64 and v and isinstance(v[0], list)
                and all(isinstance(x, list) and len(x) == len(v[0]) and
                        all(isinstance(e, (int, float)) and not isinstance(e, bool) for e in x) for x in v))

    def narrow(v):
        if isinstance(v, float):
            return float(f"{v:.{digits}g}") if math.isfinite(v) else v
        if isinstance(v, list):
            v = [narrow(x) for x in v]
            if numeric(v):
                key = tuple(tuple(x) for x in v)
                if key not in index:
                    index[key] = len(shared)
                    shared.append(v)
                return "\x00s" + str(index[key])
            return v
        if isinstance(v, dict):
            return {k: narrow(x) for k, x in v.items()}
        return v

    text = json.dumps(narrow(data), separators=(",", ":"))
    for i in range(len(shared)):
        text = text.replace('"\\u0000s%d"' % i, "S%d" % i)
    head = "".join("var S%d=%s;" % (i, json.dumps(v, separators=(",", ":"))) for i, v in enumerate(shared))
    return head + "module.exports=" + text + ";\n"


def preview(app, data, ms, dest):
    with tempfile.TemporaryDirectory() as tmp:
        for f in ("tree.js", "draw.js", "scenes.js"):
            shutil.copy2(app / f, tmp)
        script = Path(tmp) / "preview.js"
        shutil.copy2(HERE / "preview2d.js", script)
        generated = run_node([script, ms], timeout=30)
        if generated is None:
            raise ValueError("A previa 2D nao respondeu.")
        generated.check_returncode()
        proc = generated
    commands = json.loads(proc.stdout)
    frame = Image.new("RGB", (1024, 600))
    sheet = Image.open(app / "atlas.png").convert("RGB")
    draw = ImageDraw.Draw(frame)

    def shape(box, color, radius, alpha=255):
        # System.setAlpha mistura na tela; a prévia compõe uma camada RGBA.
        nonlocal frame, draw
        if alpha >= 255:
            if radius > 0:
                draw.rounded_rectangle(box, radius=radius, fill=rgb(color))
            else:
                draw.rectangle(box, fill=rgb(color))
            return
        layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        painter = ImageDraw.Draw(layer)
        if radius > 0:
            painter.rounded_rectangle(box, radius=radius, fill=rgb(color) + (alpha,))
        else:
            painter.rectangle(box, fill=rgb(color) + (alpha,))
        frame = Image.alpha_composite(frame.convert("RGBA"), layer).convert("RGB")
        draw = ImageDraw.Draw(frame)

    for kind, *p in commands:
        if kind in ("rect", "round"):
            # Com escala fracionária (toque em 1024 × 600) uma borda de 1 px vira
            # 0,78 px: arredondar as bordas para o retângulo nunca ficar negativo.
            x, y, w, h = p[:4]
            if w <= 0 or h <= 0:
                continue
            x, y = round(x), round(y)
            box = (x, y, max(x, round(x + w) - 1), max(y, round(y + h) - 1))
        if kind == "rect":
            shape(box, p[4], 0, p[5] if len(p) > 5 else 255)
        elif kind == "round":
            shape(box, p[5], min(p[4], min(w, h) // 2), p[6] if len(p) > 6 else 255)
        elif kind == "image":
            sx, sy, w, h, x, y = map(int, p)
            crop = sheet.crop((sx, sy, sx + w, sy + h))
            key = Image.new("RGB", crop.size, rgb(data["key"]))
            mask = ImageChops.difference(crop, key).convert("L").point(lambda c: 255 if c else 0)
            frame.paste(crop, (x, y), mask)
        elif kind == "text":
            s, x, y, c, size, datum = p
            anchor = "lmr"[datum % 4] + "tmb"[datum // 4]
            draw.text((x, y), s, fill=rgb(c), font=ImageFont.truetype("DejaVuSans.ttf", size), anchor=anchor)
    if dest:
        frame.save(dest)
        print("C3D 2D:", dest)


def sound_effects(data, app):
    """Efeitos curtos do perfil ES5: WAV PCM 16 bits de ate 250 ms, sem loop, pitch
    ou barramento, viram sfxN.wav tocados por System.playWav depois do quadro. Os
    demais continuam mudos como antes, mas o build diz quais sao e por que."""
    from platforms.godot.bundle import sounds

    entries = {entry["id"]: entry for entry in data.get("sounds", {}).values()}
    files, clips, players, muted = {}, [], [], []

    def visit(node):
        sound = node.get("sound")
        if node.get("type") == "AudioStreamPlayer" and sound:
            entry = entries[sound["id"]]
            pcm = base64.b64decode(entry["pcm"]) if entry.get("pcm") else b""
            rate, channels = int(entry.get("rate", 0)), int(entry.get("channels", 0))
            reason = ""
            if not pcm:
                reason = "formato de áudio sem suporte"
            elif entry.get("loop"):
                reason = "loop"
            elif sound.get("pitch", 1.0) != 1.0 or sound.get("bus", 0):
                reason = "pitch ou barramento"
            elif not 8000 <= rate <= 48000 or channels not in (1, 2) or len(pcm) % (2 * channels):
                reason = "PCM 16 bits inválido"
            elif len(pcm) > rate * channels / 2:
                reason = "mais de 250 ms"
            if reason:
                muted.append(f"{node['path']}: {reason}")
            else:
                players.append(sound)
                clips.append(dict(path=node["path"], pcm=entry["pcm"], rate=rate, channels=channels,
                                  gain=10 ** (sound.get("volume", 0) / 20)))
        for child in node.get("children", []):
            visit(child)

    for root in [*data["scenes"].values(), *data.get("constructors", {}).values()]:
        visit(root)
    for line in muted:
        print(f"C3D AVISO: {line}. O nó fica mudo no perfil 2D ES5 da S31.")
    if muted:
        compat_report.note("\n".join(f"{line}. O nó fica mudo no perfil 2D ES5 da S31." for line in muted))
    if clips:
        for sound, name in zip(players, sounds(clips, app, files)):
            sound["file"] = name
        print(f"C3D: {len(clips)} efeitos de áudio curtos para a S31")


# Propriedades que o perfil ES5 resolve no atlas, na exportacao. Mudancas em
# em execucao nao redesenham: o script compila e o aviso diz o porque.
BAKED_PROPS = re.compile(
    r"\b(?:set_stretch_mode|stretch_mode|set_expand_mode|expand_mode|set_flip_[hv]|flip_[hv]|"
    r"set_tint_(?:under|progress|over)|tint_(?:under|progress|over)|nine_patch_stretch|"
    r"set_patch_margin|set_[hv]_axis_stretch_mode|axis_stretch_(?:horizontal|vertical)|patch_margin_\w+|draw_center|"
    r"set_texture|set_region_rect|region_rect|set_expand_mode)\b")


def baked_changes(data):
    return sorted({m for src in data["scripts"].values() for m in BAKED_PROPS.findall(src)})


def build(data, args):
    with tempfile.TemporaryDirectory() as tmp:
        app = Path(tmp)
        baked = baked_changes(data)
        sources = "\n".join(data["scripts"].values())
        code = script2d.compile_all(data)
        tree = (HERE / "tree2d.js").read_text().replace("// GENERATED", rules.RUNTIME + "\n" + code)
        if baked:
            print("C3D AVISO: O perfil 2D ES5 resolve " + ", ".join(baked)
                  + " na exportação. Mudanças em execução são guardadas, mas não redesenham.")
        atlas(data, app, sources)
        sound_effects(data, app)
        (app / "tree.js").write_text(tree)
        shutil.copy2(HERE / "draw2d.js", app / "draw.js")
        (app / "scenes.js").write_text(compact_module(data))
        preview(app, data, args.ms if args else 0, None)
