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


def profiles(sky):
    # Suporte convexo por faixa de altura. O custo no aparelho independe
    # do numero de vertices da malha fonte.
    for slot, surfaces, water in sky["profiles"]:
        samples = [(p, c) for s in surfaces for p, c in
                   zip(s["points"], s.get("colors") or [s["color"]] * len(s["points"]))]
        points = np.array([p for p, _ in samples])
        colors = np.array([[(c >> n) & 255 for n in (16, 8, 0)] for _, c in samples])
        z = points[:, 2]
        bands = np.minimum(1, ((z-z.min()) * 2 / max(float(np.ptp(z)), .001)).astype(int))
        for band in range(2):
            ids = np.flatnonzero(bands == band)
            if not len(ids):
                continue
            layer = points[ids]
            indices = [int(np.argmax(layer[:, 0]*x + layer[:, 1]*y))
                       for x, y in [(1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1),(0,-1),(1,-1)]]
            vertices = ", ".join("{" + ",".join(f"{v:.6f}f" for v in layer[i]) + "}" for i in indices)
            r, g, b = map(int, colors[ids].mean(axis=0))
            tint = (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)
            yield f"{{{slot},{int(water)},{tint},{{{vertices}}}}}"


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
    lines, opaque = [], []
    for i, item in enumerate(items):
        if item["kind"] == "Control":
            continue
        parents = [k for k, parent in enumerate(items)
                   if k == i or item["path"].startswith(parent["path"] + "/")]
        visible = " && ".join(f"vars.show{k}" for k in parents)
        x, y, right, bottom = map(int, item["rect"])
        if not (0 <= x < right <= 1024 and 0 <= y < bottom <= 600):
            raise ValueError(item["path"] + ": mantenha o HUD dentro de 1024 x 600")
        color = rgb565(int(item["color"]))
        if not item.get("moving"):
            visible += f" && hud.touched({x},{y},{right},{bottom})"
        lines.append("if (" + visible + ") {")
        # Um fundo opaco permanente ja apaga o elemento a cada composicao.
        toggle = any(items[k].get("toggle") for k in parents)
        covered = any(left <= x and t <= y and r >= right and b >= bottom for left, t, r, b in opaque)
        if not covered and not item.get("moving") and (item.get("numeric") or item.get("options") or toggle):
            lines.append(f"hud.mark({x}, {y}, {right}, {bottom});")
        if item.get("moving"):
            if any(child["path"].startswith(item["path"] + "/") for child in items):
                raise ValueError(item["path"] + ": mova somente ColorRect sem filhos")
            ox, oy = map(float, item.get("origin", [0, 0]))
            lines.append(f"gdMovingBox(screen, vars.hudPos{i}, {ox}f, {oy}f, {right-x}, {bottom-y}, {color}, "
                         "[&](int l,int t,int r,int b){hud.mark(l,t,r,b);});")
        elif item["kind"] == "ColorRect":
            if not toggle and all(items[k]["visible"] for k in parents):
                opaque.append((x, y, right, bottom))
                lines.append(f"hud.protect({x}, {y}, {right}, {bottom});")
            lines.append(f"hud.box({x}, {y}, {right}, {bottom}, {color});")
        else:
            if item.get("numeric"):
                glyph = dict(item, rect=[0, 0, right-x, bottom-y], align=0, valign=0)
                spans, offsets = [], [0]
                for char in "0123456789-":
                    spans.extend(text_runs(char, glyph))
                    offsets.append(len(spans))
                advance = 1 + max(((r >> 11) & 1023) + (r & 2047) for r in spans)
                height = 1 + max(r >> 21 for r in spans)
                top = y + (bottom-y-height)*item["valign"]//2
                lines.append(f"if (vars.text{i} == -1) {{ static const uint32_t glyphs[] = {{"
                             + ",".join(map(str, spans)) + "}; static const int offsets[] = {"
                             + ",".join(map(str, offsets)) + "};"
                             + f" gdInteger(hud, vars.count{i}, glyphs, offsets, {x}, {right}, {top}, "
                             + f"{advance}, {height}, {int(item['align'])}, {color}); }}")
            for index, text in enumerate(item.get("options", [item["text"]])):
                runs = text_runs(text, item)
                if runs:
                    data = ",".join(map(str, runs))
                    lines.append(f"if (vars.text{i} == {index}) {{ static const uint32_t spans[] = {{{data}}};"
                                 f" gdText(hud, spans, {len(runs)}, {color}); }}")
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


def warm_level(levels):
    # O terreno e as folhas partilham uma unica reserva entre todas as cenas.
    users = [i for i, (p, _, _, cache, _) in enumerate(levels) if p.sway or cache[2]]
    if len(users) == 1 and users[0] != 0:
        i = users[0]
        program, _, follow, cache, _ = levels[i]
        if program.dense and cache[2] and follow is None:
            return i
    return None


def native(levels, commands, large=False, triangle_capacity=5000):
    from platforms.godot import grade, puppet
    warm = warm_level(levels)
    conversations = [f"(s.scripts.level=={i} && s.scripts.level{i}.page)"
                     for i, level in enumerate(levels) if level[0].dialogue]
    rigid = all(level[0].retain_rigid for level in levels)
    declarations, draw, step = [], [], []
    shared = levels[0][0].shared
    # O cache e opcional. Malhas adicionais usam iluminacao dinamica.
    capacity = min(12288, max(cache[1] for _, _, _, cache, _ in levels))
    for i, (program, hud, follow, cache, _) in enumerate(levels):
        if program.shared != shared:
            raise ValueError("Autoload deve ser igual em todas as cenas")
        extra = ["float lagX, lagY;"] if program.deadzone else []
        declarations.extend(["struct {", *program.fields, *extra, f"}} level{i};"])
        case = f"case {i}: {{ [[maybe_unused]] auto& vars = s.scripts.level{i};"
        draw.append(case)
        if program.precipitation:
            draw.append("gdPrecipitation(hud,vars.climate,vars.tick30);")
        draw.extend([*hud_code(hud), *program.draw, "break; }"])
        table = ",".join(str(int(v)) for v in commands[i])
        step.extend([case, program.terrain, "if (!s.scripts.ready) {",
                     f"static const int32_t commands[] = {{{table}}};",
                     "for (unsigned k=0; k<sizeof(commands)/sizeof(commands[0]); k+=2)",
                     "    if (!core_set(scratch, commands[k], commands[k+1])) return 0;"])
        if program.sky_gain != 1:
            step.append(f"s.ambient=s.ambient*{program.sky_gain}f;")
        if program.deadzone:
            step.append("vars.lagX = vars.lagY = 0;")
        if program.atmosphere:
            sky = program.atmosphere
            shapes = list(profiles(sky))
            if shapes:
                step.append("static const Atmosphere::Profile profiles[] = {" + ",".join(shapes) + "};")
                step.append(f"s.weather.profiles = profiles; s.weather.layers = {len(shapes)};")
            step.append(f"s.weather.ground = {float(sky.get('ground', 0))}f;")
            step.append(f"s.weather.aimed = {int(bool(sky.get('target')))};")
            step.append(f"s.weather.flat = {int(sky['flat_sea'])};")
            step.extend(["s.weather.active = true;", f"s.weather.lamp = {sky['slot']};",
                         f"s.weather.speed = {float(sky['speed'])}f;", f"s.weather.slope = {float(sky['slope'])}f;",
                         f"s.weather.amount = {int(sky['amount'])};", f"s.weather.color = swap({rgb565(sky['color'])});"])
        if program.ocean:
            step.append("s.ocean.active = true;")
            for slot, (length, width) in program.buoyancy.items():
                step.append(f"s.ocean.hulls |= ObjectMask(1) << {slot}; s.ocean.support[{slot}] = {slot+1};")
                step.append(f"s.ocean.hull[{slot}] = {{{float(length)}f, {float(width)}f, {{}}, {{}}}};")
        if program.sway:
            step.append(f"s.sway.mask = {program.sway}ull; s.sway.follow = {follow if follow is not None else -1};")
        if cache[2]:
            step.append(f"s.layerMask = {cache[2]}ull;")
        if cache[1]:
            step.append(f"cacheStatic(s, {cache[0]}ull);")
        if i == warm:
            step.extend(["if (ms == -1) return primeLayer(scratch, axes);",
                         "s.layerReady = s.sway.ready = s.scripts.cached;"])
        # Model commands are in place. Initialise gameplay before motion,
        # so Puppets capture starting health on every scene entry.
        step.extend(program.addon_init)
        step.append("}")
        if follow is not None:
            step.append(f"const Vec before = s.object[{int(follow)}].pos;")
        step.extend(program.steps)
        if program.day_cycle and cache[1]:
            step.append(f"if (skyChanged) cacheStatic(s, {cache[0]}ull);")
        if follow is not None:
            step.append(f"Vec delta = s.object[{int(follow)}].pos - before;")
            if program.deadzone:
                # Ignorar oscilacoes leves. Se o corpo saltar para outra ilha,
                # recentrar sem arrastar o deslocamento anterior da camera.
                step.extend([f"constexpr float margin = {program.deadzone}f;",
                             "bool jump = dot(delta, delta) > 9.0f;",
                             "auto track = [=](float d, float& lag) {",
                             "    const float offset = lag + d;",
                             "    if (jump) lag = 0.0f;",
                             "    else if (size(d) > 1.25f*dt) lag -= clamp(lag, -dt, dt);",
                             "    else lag = clamp(offset, -margin, margin);",
                             "    return offset - lag;",
                             "};",
                             "delta.x = track(delta.x, vars.lagX);",
                             "delta.y = track(delta.y, vars.lagY);"])
            step.append("s.eye = s.eye + delta; s.target = s.target + delta;")
        step.extend(program.regions)
        step.append("break; }")
    return "\n".join([
        "#ifdef C3D_DECLARE_STATE", "#define C3D_SCRIPT_STATE C3DScriptState",
        *([f"#define C3D_MAX_TRIANGLES {triangle_capacity}"] if large else []),
        *(["#define C3D_BIOME"] if any(scene[0].biome for scene in levels) else []),
        *(["#define C3D_STATIC_GEOMETRY"] if rigid or all(scene[0].static_geometry for scene in levels) else []),
        *(["#define C3D_RETAIN_RIGID"] if rigid else []),
        *(["#define C3D_STATIC_LAYER"] if any(scene[3][2] for scene in levels) else []),
        *([f"#define C3D_LIGHT_CACHE_VERTS {capacity}"] if capacity else []),
        *(["#define C3D_SWAY"] if any(scene[0].sway for scene in levels) else []),
        *(["#define C3D_ATMOSPHERE"] if any(scene[0].atmosphere for scene in levels) else []),
        *(["#define C3D_OCEAN"] if any(scene[0].ocean for scene in levels) else []),
        *(["#define C3D_DENSE_SWAY"] if any(scene[0].dense for scene in levels) else []),
        *(["#define C3D_WARM_LAYER"] if warm is not None else []),
        "#define C3D_RETAIN_HUD",
        "struct C3DScriptState { bool ready; int level, next, refresh;",
        *(["bool cached;"] if warm is not None else []), *shared, *declarations, "};",
        *([
            "#define C3D_PANEL_MASK gdPanelMask",
            "template<class State> static inline uint64_t gdPanelMask(const State& s,int strip) {",
            "if (!s.scripts.ready || !(" + " || ".join(conversations) + ")) return 0;",
            "return GDOverlay<State>::covered(s,strip,38,258,986,585); }",
        ] if conversations else []),
        *particle_code(levels),
        *puppet.code(levels),
        *grade.code(levels),
        "#ifdef C3D_CANVAS_OFFSET", '#include "canvas.h"', "#endif",
        "#define C3D_OVERLAY gdOverlay",
        "template<class State> static inline void gdOverlay(State& s, CelerScreen& screen) {",
        "if (!s.scripts.ready || !screen.px || screen.w != 1024 || screen.h != 600) return;",
        "[[maybe_unused]] GDOverlay<State> hud(s,screen);",
        "switch (s.scripts.level) {", *draw, "}",
        "#ifdef C3D_CANVAS_OFFSET", "gdCanvas.paint(hud);", "#endif", "}",
        "#else",
        "#ifdef C3D_CANVAS_OFFSET",
        "if (ms == -7) {",
        "#ifdef C3D_POSE_DAMAGE",
        "    if (!s.packet && s.layerReady) s.valid=0;",
        "    s.packet=true;",
        "#endif",
        "    return gdCanvas.apply(scratch,axes,[&](int k,int v){",
        "#ifdef C3D_POSE_DAMAGE",
        "        if ((k&255)==33) { s.changed[0]|=ObjectMask(1)<<(k>>8); s.changed[1]|=ObjectMask(1)<<(k>>8); }",
        "#endif",
        "        core_set(scratch,k,v);",
        "    });",
        "}",
        "if (ms <= -2) return gdCanvas.set(scratch,ms,axes);", "#endif",
        "#ifdef C3D_PROFILE_TICKS",
        "if (ms == -3) {",
        "    if (!s.scripts.ready) return 0;",
        "    switch (s.scripts.level) {",
        *(f"    case {i}: return s.scripts.level{i}.tick30;" for i, level in enumerate(levels) if level[0].biome),
        "    default: return 0; }",
        "}",
        "#endif",
        "const bool boot = !s.scripts.ready;",
        "if (boot) { s.scripts.level = s.scripts.next = 0; }",
        *([f"if (boot && ms == -1) s.scripts.level = {warm};"] if warm is not None else []),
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
