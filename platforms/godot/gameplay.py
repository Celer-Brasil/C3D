"""Lower scene-authored gameplay resources to native state and retained HUD commands."""

import base64
import io
import math
import re

from PIL import Image, ImageFont

from .biome import number
from .bundle import rgb565


def color(rgb):
    return rgb565((rgb << 8) | 255)


def image_runs(encoded, x, y):
    if not encoded:
        return []
    with Image.open(io.BytesIO(base64.b64decode(encoded))) as src:
        w, h = src.size
        if not (0 <= x <= 1024 - w and 0 <= y <= 600 - h and w <= 64 and h <= 64):
            raise ValueError("ControllerIcons fora da área de desenho")
        rgba = src.convert("RGBA")
        out = []
        for row in range(h):
            last = None
            start = 0
            for col in range(w + 1):
                r, g, b, a = rgba.getpixel((col, row)) if col < w else (0, 0, 0, 0)
                c = color((r << 16) | (g << 8) | b) if a >= 100 else None
                if c == last:
                    continue
                if last is not None:
                    out.append(last << 16 | row << 10 | start << 4 | (min(col - start, 16) - 1))
                    for k in range(start + 16, col, 16):
                        out.append(last << 16 | row << 10 | k << 4 | (min(col - k, 16) - 1))
                start, last = col, c
        return out


def icons(program, entries, init, inputs):
    program.fields.append("bool pad;")
    init.append("vars.pad = false;")
    inputs.append("if (ms >= 0 && vars.pad != bool(ms & 131072)) { vars.pad = !vars.pad;")
    for i, item in enumerate(entries):
        x, y = int(item["x"]), int(item["y"])
        right, bottom = min(x + 64, 1024), min(y + 64, 600)
        inputs.append(f"GDOverlay<State>::invalidate(s,{x},{y},{right},{bottom});")
        program.draw.append(f"if (hud.touched({x},{y},{right},{bottom})) {{")
        for device, img in enumerate(item["images"]):
            spans = image_runs(img, x, y)
            if spans:
                program.draw.extend(
                    [
                        f"if (vars.pad == {device}) {{ static const uint32_t runs[] = {{"
                        + ",".join(map(str, spans))
                        + "};",
                        f"for (auto run:runs) {{ int x={x}+int((run>>4)&63), y={y}+int((run>>10)&63);",
                        "gdBox(screen,x,y,x+int(run&15)+1,y+1,uint16_t(run>>16)); } }",
                    ]
                )
        program.draw.append("}")
    inputs.append("}")


class Text:
    """Only include glyphs used by reachable cues, shared by the whole level."""

    def __init__(self):
        self.font = None
        self.ids = {}
        self.cache = {}

    def width(self, text):
        return sum(self.advance(c) for c in text)

    def advance(self, char):
        if self.font is None:
            self.font = ImageFont.truetype("DejaVuSans-Bold.ttf", 20)
        if char not in self.cache:
            self.cache[char] = round(self.font.getlength(char))
        return self.cache[char]

    def line(self, text, x, y, ink):
        if not text:
            return ""
        if x + self.width(text) > 1016 or y + 27 > 600:
            raise ValueError("Texto do diálogo fora do painel: " + text[:50])
        ids = [self.ids.setdefault(c, len(self.ids)) for c in text]
        if len(self.ids) > 256:
            raise ValueError("Use até 256 glifos por cena")
        return (
            "{ static const uint8_t msg[] = {"
            + ",".join(map(str, ids))
            + f"}}; drawLine(msg,{len(ids)},{x},{y},{color(ink)}); }}"
        )

    def wrap(self, text, width):
        result = []
        for word in text.split():
            if not result or self.width(result[-1] + " " + word) > width:
                result.append(word)
            else:
                result[-1] += " " + word
        return result

    def code(self):
        if not self.ids:
            return []
        offsets, advances, runs = [0], [], []
        for char in self.ids:
            mask, (dx, dy) = self.font.getmask2(char, mode="L")
            w, h = mask.size
            for y in range(h):
                start = None
                for x in range(w + 1):
                    if x < w and mask[y * w + x] >= 90:
                        if start is None:
                            start = x
                    elif start is not None:
                        if not (0 <= y + dy < 32 and 0 <= start + dx + 2 < 32 and x - start < 32):
                            raise ValueError("Glifo fora da grade do diálogo: " + char)
                        runs.append((y + dy) << 10 | (start + dx + 2) << 5 | (x - start))
                        start = None
            offsets.append(len(runs))
            advances.append(self.advance(char))
        return [
            "static const uint16_t glyph[] = {" + ",".join(map(str, runs)) + "};",
            "static const uint16_t offset[] = {" + ",".join(map(str, offsets)) + "};",
            "static const uint8_t advance[] = {" + ",".join(map(str, advances)) + "};",
            "[[maybe_unused]] bool clipGlyphs=false;",
            """auto drawLine = [&](const uint8_t* t,int n,int x,int y,uint16_t c) {
                    for (int j=0;j<n;++j) {
                        int id=t[j];
                        // Only the panel uses hud.box for every background fill.
                        // Its dirty edges must not repaint every glyph in PSRAM.
                        if (clipGlyphs && !hud.touched(x-2,y,c3d::min(x+30,1024),c3d::min(y+32,600))) {
                            x+=advance[id];
                            continue;
                        }
                        for (int k=offset[id]; k<offset[id+1]; ++k) {
                            int g=glyph[k], a=x+((g>>5)&31)-2, b=y+(g>>10);
                            gdBox(screen,a,b,a+(g&31),b+1,c);
                        }
                        x+=advance[id];
                    }
                };""",
        ]


def expand(text, state):
    def lookup(match):
        key = match.group(1).strip()
        if key not in state:
            raise ValueError("Defina c3d_state." + key + " no participante do diálogo")
        return str(state[key])

    return re.sub(r"{{(.*?)}}", lookup, text)


def graph(book, cue, state):
    """Follow the DMCompiler output, preserving cycles without recursive expansion."""
    if cue not in book["cues"]:
        raise ValueError("Título de diálogo desconhecido: " + cue)
    lines = book["lines"]
    pending, ids, pages = [], {}, []

    def follow(key):
        visited = set()
        events = []
        while key and key not in ("end", "end!"):
            if key in visited or key not in lines:
                raise ValueError("Transição inválida do diálogo em " + str(key))
            visited.add(key)
            row = lines[key]
            kind = row["type"]
            if kind == "dialogue":
                if key not in ids:
                    pending.append(key)
                    ids[key] = len(ids) + 1
                return ids[key], events
            if kind == "condition":
                tokens = row["condition"]["expression"]
                name = tokens[0]["value"]
                if (
                    name not in state
                    or len(tokens) not in (1, 3)
                    or (len(tokens) == 3 and tokens[1]["value"] != "==")
                ):
                    raise ValueError("Condição do diálogo sem valor em c3d_state: " + name)
                ok = bool(state[name]) if len(tokens) == 1 else state[name] == tokens[2]["value"]
                key = row.get("next_id" if ok else "next_id_after")
                continue
            if kind == "mutation":
                functions = row["mutation"]["expression"]
                if len(functions) != 1 or functions[0].get("function") not in (
                    "tell",
                    "sign_quest",
                    "deliver_quest",
                    "draw_key",
                ):
                    raise ValueError("Mutação de diálogo incompatível em " + str(key))
                call = functions[0]
                events.append(
                    (call["function"], call["value"][0][0].get("value", "") if call.get("value") else "")
                )
            elif kind not in ("cue", "goto", "", "else"):
                raise ValueError("Instrução de diálogo sem suporte: " + kind)
            key = row.get("next_id")
        return 0, events

    first = follow(book["cues"][cue])
    for key in pending:
        row = lines[key]
        after = lines.get(row.get("next_id"), {})
        responses = [lines[k] for k in after.get("responses", [])] if after.get("type") == "response" else []
        if len(responses) > 5 or any(c.get("condition") for c in responses):
            raise ValueError("Use até cinco respostas incondicionais por página")
        choices = [(expand(c["text"], state), follow(c.get("next_id"))) for c in responses]
        if not choices:
            route = follow(row.get("next_id"))
            choices = [("Continuar" if route[0] else "Fechar", route)]
        variants = row.get("siblings") or [{"id": key, "weight": 1}]
        if any(v.get("condition") or v.get("weight", 1) != 1 for v in variants):
            raise ValueError("Variações de fala precisam ter pesos iguais e nenhuma condição")
        pages.append(
            (
                expand(row.get("character", ""), state),
                [expand(lines[v["id"]]["text"], state) for v in variants],
                choices,
            )
        )
    return first, pages


def slot_of(objects, path):
    slots = [i for i, o in enumerate(objects) if o.get("path") == path]
    if not slots:
        slots = [i for i, o in enumerate(objects) if o.get("path", "").rpartition("/")[0] == path]
    if len(slots) != 1:
        raise ValueError(path + ": forneça uma malha individual para o participante")
    return slots[0]


def pickups(program, data, objects, eye, inputs):
    """The receiver owns capacity and rewards. Only consume an accepted pickup."""
    program.tap = program.input_used = True
    gate = "!vars.page && ((ms>>18)&7)!=7 && " if data.get("talk") else ""
    inputs.append("if (" + gate + "actionTap) { float best=1.e10f; int found=-1;")
    cases = []
    for item in data["pickups"]:
        slot = slot_of(objects, item["path"])
        method = "take_" + item["item"]
        take = program.receivers.get((item["receiver"], method))
        check = program.receivers.get((item["receiver"], "fits_" + item["item"]))
        if not take or take[1] != "void" or (check and check[1] != "bool"):
            raise ValueError(
                item["receiver"] + ": implemente " + method + "(int, int, float) -> void e confira fits_"
            )
        radius = float(item["radius"])
        if not 0 < radius <= 128:
            raise ValueError(item["path"] + ": alcance de coleta inválido")
        inputs.append(
            f"{{ Vec d=s.object[{slot}].pos-{eye}; float dd=dot(d,d); "
            f"if (s.slotVisible({slot}) && dd<best && dd<={number(radius * radius)}) {{best=dd; found={slot};}} }}"
        )
        args = f"{int(item['amount'])},{int(item['xp'])},{number(item['heal'])}"
        condition = f"{check[0]}({args})" if check else "true"
        cases.append(
            f"case {slot}: if ({condition}) {{ {take[0]}({args}); setVisible({slot},false); }} actionTap=false; break;"
        )
    inputs.extend(["switch (found) {", *cases, "} }"])


def greeting_top(data):
    # Leave the combat health bars and controller icon visible.
    rows = (len(data.get("enemies", []))+1)//2
    return 31 + 56 * max(1, rows) if rows or data.get("hero") else 39


def dialogues(program, data, objects, eye, text, init, inputs):
    top = greeting_top(data)
    program.tap = program.dialogue = program.input_used = True
    program.fields.append("int page, choice, speaker, lastEvent, said; bool stick; unsigned visit;")
    init.append(
        "vars.page=vars.choice=vars.lastEvent=vars.said=0; vars.speaker=-1; vars.stick=false; vars.visit=0;"
    )
    entries = []
    speech, draw, next_page, counts = [], [], [], [0]
    events = {}

    def jump(route, base, slot):
        dest, actions = route
        code = []
        for kind, arg in actions:
            name = kind + (":" + str(arg) if arg else "")
            handler = item.get("events", {}).get(name)
            if handler is not None:
                symbol = program.handlers.get((item["path"], handler))
                if not symbol:
                    raise ValueError(item["path"] + ": callback sem parâmetros ausente para " + name)
                code.append(symbol + "();")
            elif kind != "tell":
                raise ValueError(item["path"] + ": associe c3d_events a " + name)
            event = events.setdefault((kind, arg), len(events) + 1)
            code.append(f"vars.lastEvent={event};")
            if kind == "tell":
                code.append("++vars.said;")
        code.append(
            f"vars.page={base + dest if dest else 0}; vars.speaker={slot}; vars.choice=0; ++vars.visit;"
        )
        return " ".join(code)

    for item in data["talk"]:
        slot = slot_of(objects, item["path"])
        first, pages = graph(data["books"][item["book"]], item["cue"], item.get("state", {}))
        radius = float(item["radius"])
        if not 0 < radius <= 128 or not pages:
            raise ValueError(item["path"] + ": diálogo vazio ou alcance inválido")
        base = len(counts) - 1
        entries.append(
            f"{{ Vec d=s.object[{slot}].pos-{eye}; float dd=dot(d,d); "
            f"if (s.slotVisible({slot}) && dd<best && dd<={number(radius * radius)}) {{best=dd; found={slot};}} }}"
        )
        speech.append(f"case {slot}: " + jump(first, base, slot) + " break;")
        for speaker, variants, choices in pages:
            page = len(counts)
            counts.append(len(choices))
            draw.append(f"case {page}: {{")
            draw.append(text.line(speaker, 65, 272, 0xFFD58D))
            for j, variant in enumerate(variants):
                lines = text.wrap(variant, 885)
                if len(lines) > 3:
                    raise ValueError("Separe em falas de até três linhas: " + variant[:50])
                draw.append(f"if ((vars.visit-1)%{len(variants)}=={j}) {{")
                draw.extend(text.line(line, 65, 302 + 25 * k, 0xFFF8EB) for k, line in enumerate(lines))
                draw.append("}")
            next_page.append(f"case {page}: switch (chosen) {{")
            for j, (label, route) in enumerate(choices):
                y = 385 + 37 * j
                draw.append(
                    f"hud.box(60,{y},964,{y + 34},vars.choice=={j}?{color(0x376A6B)}:{color(0x233B47)});"
                )
                draw.append(text.line(label, 77, y + 4, 0xFFF8EB))
                next_page.append(f"case {j}: " + jump(route, base, slot) + " break;")
            next_page.append("} break;")
            draw.append("break; }")
    inputs.extend(
        [
            "{ const int oldPage=vars.page, oldChoice=vars.choice;",
            "static const uint8_t choices[] = {" + ",".join(map(str, counts)) + "};",
            "if (vars.page) { int count=choices[vars.page];",
            "if (size(axisZ)>.5f && !vars.stick) vars.choice=(vars.choice+count+(axisZ>0?1:-1))%count;",
            "vars.stick=size(axisZ)>.5f;",
            "if (actionTap) { int target=(ms>>18)&7; int chosen=target?target-1:vars.choice;",
            "if (target==7) vars.page=0; else if (chosen<count) switch(vars.page) {",
            *next_page,
            "} } axisX=axisZ=0; actionTap=false;",
            "} else if (actionTap && ((ms>>18)&7)!=7) { int found=-1; float best=1.e10f;",
            *entries,
            "switch(found) {",
            *speech,
            "} if (vars.page) actionTap=false; }",
            "if (oldPage!=vars.page || (oldPage && (ms&65536))) GDOverlay<State>::invalidate(s,38,258,986,585);",
            "else if (oldChoice!=vars.choice) {",
            "GDOverlay<State>::invalidate(s,60,385+oldChoice*37,964,419+oldChoice*37);",
            "GDOverlay<State>::invalidate(s,60,385+vars.choice*37,964,419+vars.choice*37); }",
            f"if ((!oldPage)!=(!vars.page)) GDOverlay<State>::invalidate(s,126,{top},898,{top+70}); }}",
        ]
    )
    program.draw.extend(
        [
            "if (vars.page && hud.touched(38,258,986,585)) { clipGlyphs=true;",
            f"hud.box(38,258,986,585,{color(0x152933)});",
            text.line("Fechar   x", 849, 271, 0xBAD7D9),
            "switch(vars.page) {",
            *draw,
            "} clipGlyphs=false; }",
        ]
    )


def players(program, data, objects, eye, text, init):
    top = greeting_top(data)
    # LimboAI's greeting tasks are synchronous. Compile the actual selector
    # order to short-circuit C++ instead of dispatching through a tree VM.
    for index, entry in enumerate(data["players"]):
        slot = slot_of(objects, entry["path"])
        npc = f"s.object[{slot}]"
        quiet, bubble, age = (f"vars.{a}{index}" for a in ("quiet", "bubble", "age"))
        program.fields.append(f"int quiet{index},bubble{index},age{index};")
        init.append(f"{quiet}={bubble}={age}=0;")
        messages = []

        def task(node):
            kind = node["type"]
            children = [task(child) for child in node["children"]]
            if kind in ("BTSelector", "BTDynamicSelector", "BTSequence") and children:
                return "(" + (" && " if kind == "BTSequence" else " || ").join(children) + ")"
            if kind == "BTAlwaysSucceed" and len(children) == 1:
                return f"((void){children[0]},true)"
            if kind == "nearby":
                return f"(dot(delta,delta)<{number(node['distance'] ** 2)} && size(delta.z)<{number(node['height'])})"
            if kind == "face":
                angle = "int(gdAtan2(-delta.y,-delta.x)*10430.378f)" if node["hero"] else "0"
                weight = number(1 - math.exp(-float(node["speed"]) / 30))
                return (
                    "([&](){int turn=int16_t("
                    + angle
                    + "-"
                    + npc
                    + ".yaw); "
                    + npc
                    + ".yaw=int16_t("
                    + npc
                    + ".yaw+int(turn*"
                    + weight
                    + ")); return true; }())"
                )
            if kind == "greet":
                if node["roles"] and entry["role"] not in node["roles"]:
                    return "false"
                if node["when"] != "always" and not entry["state"].get(node["when"]):
                    return "false"
                cue = entry["state"].get("banter_cue", "") if node["banter"] else node["cue"]
                turns = ""
                if cue:
                    book = data["books"][entry["book"]]
                    _, pages = graph(book, cue, entry["state"])
                    texts = pages[0][1]
                    turns = f"{bubble}={len(messages) + 1}+int(random%{len(texts)}u); {age}=90;"
                    messages.extend(texts)
                lo = max(1, int(30 * node["min"]))
                spread = max(1, int(30 * node["max"]) - lo + 1)
                return f"({quiet}>0 || [&](){{ {quiet}={lo}+int((random>>8)%{spread}u); {turns} return true; }}())"
            raise ValueError(entry["path"] + ": tarefa sem semântica nativa " + kind)

        rule = task(entry["tree"])
        gate = "!vars.page && " if program.dialogue else ""
        program.fixed_steps.extend(
            [
                "{",
                f"if ({quiet}>0) --{quiet};",
                f"if ({age}>0 && --{age}==0) {{ {bubble}=0; GDOverlay<State>::invalidate(s,126,{top},898,{top+70}); }}",
                f"if ({gate}s.slotVisible({slot})) {{",
                f"[[maybe_unused]] Vec delta={eye}-{npc}.pos;",
                f"[[maybe_unused]] unsigned random=vars.tick30*1664525u+1013904223u+{index}u;",
                f"int previous={bubble}; (void){rule};",
                f"if ({bubble}!=previous) GDOverlay<State>::invalidate(s,126,{top},898,{top+70});",
                "} }",
            ]
        )
        if messages:
            program.draw.append(f"if ({gate}{bubble} && hud.touched(126,{top},898,{top+70})) {{")
            program.draw.append(f"gdBox(screen,126,{top},898,{top+70},{color(0x182B36)}); switch ({bubble}) {{")
            for j, msg in enumerate(messages):
                lines = text.wrap(msg, 720)
                if len(lines) > 2:
                    raise ValueError(entry["path"] + ": saudação extensa")
                program.draw.append(f"case {j + 1}:")
                program.draw.extend(
                    text.line(
                        line, 512 - text.width(line) // 2, top + 22 - 13 * (len(lines) - 1) + k * 26, 0xFFF6DE
                    )
                    for k, line in enumerate(lines)
                )
                program.draw.append("break;")
            program.draw.append("} }")


def camera(program, current, setup, actor, init, inputs, impulse):
    lens = current.get("phantom", {})
    if not lens:
        return
    conversation = lens.get("conversation") if program.dialogue else None
    if actor < 0 and not conversation and not impulse:
        return
    base = setup["target"]
    eye = current["eye"]

    def vec(v):
        return "Vec{" + ",".join(map(number, v)) + "}"

    program.fields.extend(["float focus;", "c3d::Vec offset;"])
    origin = f"s.object[{actor}].pos" if actor >= 0 else "Vec{}"
    init.append(f"vars.focus=0; vars.offset={vec(base)}-{origin};")
    steps = ["{", f"Vec center={origin}+vars.offset;", f"Vec arm={vec([e - b for e, b in zip(eye, base)])};"]
    if actor >= 0 and lens.get("deadzone"):
        margin = number(lens["deadzone"])
        program.fields.append("c3d::Vec tracking;")
        init.append(f"vars.tracking={vec(base)};")
        # Keep the exploration anchor separate from dialogue focus and camera shake.
        steps.extend([
            f"constexpr float margin={margin};",
            "auto& track=vars.tracking; Vec gap=center-track;",
            "if (dot(gap,gap)>9.f+2*margin*margin) track=center;",
            "track.x=clamp(track.x,center.x-margin,center.x+margin);",
            "track.y=clamp(track.y,center.y-margin,center.y+margin);",
            "track.z=center.z; center=track;",
        ])
    if conversation:
        speed = 1 / max(1.0, 30.0 * conversation["duration"])
        talk = (
            setup["focal"]
            * math.tan(math.radians(current["fov"] * 0.5))
            / math.tan(math.radians(conversation["fov"] * 0.5))
        )
        steps.extend(
            [
                f"vars.focus=clamp(vars.focus+(vars.page?{number(speed)}:-{number(speed)}),0.f,1.f);",
                "float w=vars.focus*vars.focus*(3.f-2.f*vars.focus);",
                "arm=arm*(1.f-.24f*w);",
                f"s.focal=gdLerp({number(setup['focal'])},{number(talk)},w);",
                f"if (vars.speaker>=0) center=center+(s.object[vars.speaker].pos+{vec(conversation['offset'])}-center)*w;",
            ]
        )
    if impulse:
        frequency, duration = impulse
        ticks = max(1, round(duration * 30))
        if not 0 < frequency <= 15 or not 0 < duration <= 10:
            raise ValueError("Impulso da câmera fora dos limites de 30 Hz")
        program.fields.append("int shake;")
        init.append("vars.shake=0;")
        inputs.append(f"if (actionTap) vars.shake={ticks};")
        steps.append(
            f"if (vars.shake>0) {{ int i={ticks}-vars.shake; "
            f"arm.z+=sine(i*{round(frequency * 65536 / 30)})*vars.shake*{number(0.055 / ticks)}; --vars.shake; }}"
        )
    steps.extend(["s.target=center; s.eye=center+arm*biome::armLength(s,center,arm); aim(s);", "}"])
    program.fixed_steps.extend(steps)


def compile_gates(program, data, gates, eye, text, init, inputs):
    def vec(values):
        return "Vec{" + ",".join(map(number, values)) + "}"

    program.tap = program.input_used = True
    program.fields.append("int nearestGate; bool opening;")
    init.append("vars.nearestGate=-1; vars.opening=false;")
    mask = int(data.get("hero", {}).get("mask", 1))
    visible = "!vars.page" if program.dialogue else "true"
    scan = ["{ float best=1.e10f; int nearest=-1; bool opened=false;", f"if ({visible}) {{"]
    for slot, motion in gates:
        ref, leaf = f"vars.gate{slot}", f"s.object[{slot}]"
        program.fields.append(f"GDGate gate{slot};")
        degrees, reach = motion["degrees"], motion["reach"]
        if not 0 <= degrees <= 150 or not 0 < reach <= 128:
            raise ValueError("Ângulo ou alcance de portão inválido")
        init.append(f"{ref}={{{number(degrees)},{number(degrees)},17,s.solids,{int(degrees >= 75)}}};")
        update = [f"{ref}.advance({leaf});"]
        box = motion.get("box")
        if box and int(box["layer"]) & mask:
            init.append("if (s.solids+8>kSolids) { return 0; } s.solids+=8;")
            update.append(f"{ref}.collide(s,{leaf},{vec(box['center'])},{vec(box['x'])},{vec(box['z'])});")
        init.extend(update)
        program.fixed_steps.extend([f"if ({ref}.tick<17) {{", *update, "}"])
        scan.extend([
            f"{{ Vec d={eye}-{vec(motion['center'])}; float dd=dot(d,d);",
            f"if (s.slotVisible({slot}) && dd<best && dd<={number(reach*reach)}) {{nearest={slot}; best=dd;}} }}",
        ])
    scan.append("}")
    for slot, _ in gates:
        ref = f"vars.gate{slot}"
        scan.append(f"if (nearest=={slot}) {{ if (actionTap) {{ {ref}.toggle(); actionTap=false; }} opened={ref}.open; }}")
    scan.extend([
        "if (nearest!=vars.nearestGate || opened!=vars.opening) GDOverlay<State>::invalidate(s,360,456,664,502);",
        "vars.nearestGate=nearest; vars.opening=opened; }",
    ])
    inputs.extend(scan)
    program.draw.extend([
        "if (vars.nearestGate>=0 && hud.touched(360,456,664,502)) {",
        f"gdBox(screen,360,456,664,502,{color(0x192E37)});",
        "if (vars.opening) " + text.line("Fechar portão", 512-text.width("Fechar portão")//2, 466, 0xFFF6DE),
        "else " + text.line("Abrir portão", 512-text.width("Abrir portão")//2, 466, 0xFFF6DE),
        "}",
    ])


def compile_scene(program, data, current, setup, objects, actor):
    gates = [(i, o["motion"]) for i, o in enumerate(objects) if o.get("motion", {}).get("kind") == "gate"]
    if not data and not current.get("phantom") and not gates:
        return
    program.grade = data.get("grade", [])
    init, inputs = [], []
    text = Text()
    if data.get("hero"):
        actor = slot_of(objects, data["hero"]["path"])
    eye = f"s.object[{actor}].pos" if actor >= 0 else "s.eye"
    if data.get("icons"):
        icons(program, data["icons"], init, inputs)
    if data.get("pickups"):
        pickups(program, data, objects, eye, inputs)
    if data.get("talk"):
        dialogues(program, data, objects, eye, text, init, inputs)
    if gates:
        compile_gates(program, data, gates, eye, text, init, inputs)
    if data.get("players"):
        players(program, data, objects, eye, text, init)
    if data.get("enemies") or data.get("hero"):
        from . import combat
        combat.compile_enemies(program,data,objects,actor,text,init,inputs)
    impulse = (
        data.get("impulse") if any(o.get("motion", {}).get("kind") == "puppet" for o in objects) else None
    )
    camera(program, current, setup, actor, init, inputs, impulse)
    program.draw[:0] = text.code()
    pos = program.before_process
    program.steps[pos:pos] = inputs
    program.addon_init.extend(init)
