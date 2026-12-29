"""Montagem das cenas CLRN. HUD e comandos sao dados constantes no modulo."""
import base64
import io
import wave

import numpy as np


def sounds(clips, out, files):
    if len(clips) > 255:
        raise ValueError("Limite de 255 efeitos por cena")
    names = []
    for clip in clips:
        pcm = base64.b64decode(clip["pcm"], validate=True)
        rate, channels = int(clip["rate"]), int(clip["channels"])
        if (not 8000 <= rate <= 48000 or channels not in (1, 2) or not pcm or
                len(pcm) % (2 * channels) or len(pcm) > rate * channels / 2):
            raise ValueError(clip["path"] + ": PCM 16 bits invalido ou maior que 250 ms")
        # ES8389 da Guition usa BCLK = 32 * Fs. O driver so tem estes
        # divisores. Subir para o proximo evita perder agudos por decimacao.
        target = next(hz for hz in (8000, 16000, 44100, 48000) if hz >= rate)
        samples = np.frombuffer(pcm, dtype="<i2").reshape(-1, channels)
        if target != rate:
            count = round(len(samples) * target / rate)
            t = np.arange(count) * rate / target
            frames = np.arange(len(samples))
            samples = np.column_stack([np.interp(t, frames, channel) for channel in samples.T])
            rate = target
        pcm = np.rint(samples * float(clip["gain"])).clip(-32768, 32767).astype("<i2").tobytes()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setparams((channels, 2, rate, 0, "NONE", ""))
            wav.writeframes(pcm)
        data = buffer.getvalue()
        if data not in files:
            name = f"sfx{len(files)}.wav"
            (out / name).write_bytes(data)
            files[data] = name
        names.append(files[data])
    return names


def rgb565(rgba):
    if rgba & 255 != 255:
        raise ValueError("Use cores opacas no HUD")
    value = ((rgba >> 16) & 0xf800) | ((rgba >> 13) & 0x7e0) | ((rgba >> 11) & 31)
    return (value >> 8) | ((value & 255) << 8)


def text_runs(text, item):
    # Rasterizar somente os textos usados. Cada trecho cabe em 32 bits.
    from PIL import ImageFont
    if not text:
        return []
    if len(text) > 128 or any(ord(c) < 32 or ord(c) > 255 for c in text):
        raise ValueError(item["path"] + ": use ate 128 caracteres Latin-1 em uma linha")
    size = int(item["size"])
    if not 8 <= size <= 80:
        raise ValueError(item["path"] + ": use fonte de 8 a 80 px")
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError as error:
        raise ValueError("Instale a fonte DejaVu Sans Bold para exportar Label.") from error
    mask = font.getmask(text, mode="L")
    w, h = mask.size
    x, y, right, bottom = map(int, item["rect"])
    if w > right - x or h > bottom - y:
        raise ValueError(item["path"] + ": aumente o retangulo do Label para caber " + text)
    if item["align"] not in (0, 1, 2) or item["valign"] not in (0, 1, 2):
        raise ValueError(item["path"] + ": alinhamento invalido")
    x += (right - x - w) * int(item["align"]) // 2
    y += (bottom - y - h) * int(item["valign"]) // 2
    spans = []
    for row in range(h):
        start = None
        for col in range(w + 1):
            if col < w and mask[row*w + col] >= 100:
                if start is None:
                    start = col
            elif start is not None:
                spans.append(((row+y) << 21) | ((x+start) << 11) | (col-start))
                start = None
    return spans


def hud_code(items):
    lines = []
    for i, item in enumerate(items):
        if item["kind"] == "Control":
            continue
        visible = " && ".join(f"vars.show{k}" for k, parent in enumerate(items)
                              if k == i or item["path"].startswith(parent["path"] + "/"))
        x, y, right, bottom = map(int, item["rect"])
        if not (0 <= x < right <= 1024 and 0 <= y < bottom <= 600):
            raise ValueError(item["path"] + ": mantenha o HUD dentro de 1024 x 600")
        color = rgb565(int(item["color"]))
        lines.append("if (" + visible + ") {")
        if item["kind"] == "ColorRect":
            lines.append(f"gdBox(screen, {x}, {y}, {right}, {bottom}, {color});")
        else:
            for index, text in enumerate(item.get("options", [item["text"]])):
                runs = text_runs(text, item)
                if runs:
                    data = ",".join(map(str, runs))
                    lines.append(f"if (vars.text{i} == {index}) {{ static const uint32_t spans[] = {{{data}}};"
                                 f" gdText(screen, spans, {len(runs)}, {color}); }}")
        lines.append("}")
    return lines


def particle_code(levels):
    def num(value):
        if not np.isfinite(value) or abs(value) > 1e6:
            raise ValueError("Parametro de particulas fora do intervalo.")
        return repr(float(value)) + "f"

    def vec(values):
        return "{" + ",".join(map(num, values)) + "}"

    if not any(level[-1] for level in levels):
        return []
    lines = ["#define C3D_CUSTOM_POSE gdParticles",
             "template<class State> static inline bool gdParticles(State& s, int slot) {",
             "switch (s.scripts.level * 24 + slot) {"]
    for scene, (_, _, _, _, emitters) in enumerate(levels):
        for slot, data in emitters.items():
            lines.append(f"case {scene*24+slot}: {{ static constexpr GDParticle items[] = {{")
            for origin, velocity, phase, _ in data["items"]:
                lines.append("{" + ",".join([vec(origin), vec(velocity), num(phase)]) + "},")
            args = [vec(data["gravity"]), num(data["lifetime"]), num(data["speed"]),
                    num(data["preprocess"]), "true" if data["once"] else "false"]
            lines.append("}; gdEmit(s, slot, items, " + ",".join(args) + "); return true; }")
    return lines + ["default: return false; } }"]


def native(levels, commands):
    declarations, draw, step = [], [], []
    capacity = max(cache[1] for _, _, _, cache, _ in levels)
    for i, (program, hud, follow, cache, _) in enumerate(levels):
        declarations.extend(["struct {", *program.fields, f"}} level{i};"])
        case = f"case {i}: {{ [[maybe_unused]] auto& vars = s.scripts.level{i};"
        draw.extend([case, *hud_code(hud), "break; }"])
        table = ",".join(str(int(v)) for v in commands[i])
        step.extend([case, "if (!s.scripts.ready) {",
                     f"static const int32_t commands[] = {{{table}}};",
                     "for (unsigned k=0; k<sizeof(commands)/sizeof(commands[0]); k+=2)",
                     "    if (!core_set(scratch, commands[k], commands[k+1])) return 0;"])
        if cache[2]:
            step.append(f"s.layerMask = {cache[2]}u;")
        if cache[1]:
            step.append(f"cacheStatic(s, {cache[0]}u);")
        step.append("}")
        if follow is not None:
            step.append(f"const Vec before = s.object[{int(follow)}].pos;")
        step.extend(program.steps)
        if follow is not None:
            step.extend([f"const Vec delta = s.object[{int(follow)}].pos - before;",
                         "s.eye = s.eye + delta; s.target = s.target + delta;"])
        step.append("break; }")
    return "\n".join([
        "#ifdef C3D_DECLARE_STATE", "#define C3D_SCRIPT_STATE C3DScriptState",
        *(["#define C3D_STATIC_LAYER"] if any(scene[3][2] for scene in levels) else []),
        *([f"#define C3D_LIGHT_CACHE_VERTS {capacity}"] if capacity else []),
        "struct C3DScriptState { bool ready; int level, next;", *declarations, "};",
        *particle_code(levels),
        "#define C3D_OVERLAY gdOverlay",
        "template<class State> static inline void gdOverlay(const State& s, CelerScreen& screen) {",
        "if (!s.scripts.ready || !screen.px || screen.w != 1024 || screen.h != 600) return;",
        "switch (s.scripts.level) {", *draw, "} }",
        "#else",
        "if (!s.scripts.ready) { s.scripts.level = s.scripts.next = 0; }",
        "else if (s.scripts.next) {",
        "    const int next = s.scripts.next - 1;",
        "    core_set(scratch, SetReset, 0);",
        "    if (!core_set(scratch, SetPack, kArena)) return 0;",
        "    s.scripts.level = next; s.scripts.next = 0;",
        "}",
        "switch (s.scripts.level) {", *step, "default: return 0; }",
        "return 1u | (unsigned(s.scripts.level) << 1) | (sound << 8);",
        "#endif", ""
    ])
