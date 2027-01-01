"""Lower GDNC rc6.6's structured instruction dump to C++ functions.

Never interpolate identifiers, types or constants from the dump into source.
Names get integer IDs, and unsupported operations fail the export.
"""

import json
import re
from dataclasses import dataclass

# Skip quoted strings while looking for field boundaries (including resource paths).
TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|(?:^| )([a-z_]+)=')
ARG = re.compile(
    r'"(?:[^"\\]|\\.)*"|, (?=(?:temp|local|member|const|param)\[|self:|nil:)'
)
SLOT = re.compile(r"(local|member|param|temp)\[(\d+)\]:(.+)")
OPS = dict(
    zip(
        "+ - * / % == != < <= > >= and or in".split(),
        "Add Sub Mul Div Mod Eq Ne Lt Le Gt Ge And Or In".split(),
    )
)
TYPES = {
    "Rect2": "RECTANGLE",
    "Color": "COLOR",
    "int": "INT",
    "float": "REAL",
    "bool": "BOOL",
    "String": "STR",
    "StringName": "STR",
    "Vector2": "VEC",
    "Vector3": "VEC3",
    "Vector2i": "IVEC",
    "InputEventMouseMotion": "MOUSE_MOTION",
    "InputEventMouseButton": "EVENT",
    "InputEventAction": "ACTION_EVENT",
    "InputEventScreenTouch": "SCREEN_TOUCH",
    "InputEventScreenDrag": "SCREEN_DRAG",
    "Dictionary": "DICT",
}
SPACE_METHODS = set(
    """is_stopped get_contact_count get_license_text apply_central_impulse apply_central_force get_camera_transform
distance_squared_to direction_to get_parent_node_3d rotate_x rotate_y rotate_z atan ceili maxf minf
add_point connect_points get_closest_point get_point_path set_shader_parameter minf
get_axis get_rid is_action_just_pressed length_squared get_euler rotated deg_to_rad reset_physics_interpolation look_at_from_position look_at is_action_just_released is_colliding length distance_to dot has resize pick_random
abs clampf lerp lerpf move_toward linear_to_db print_debug push_error push_warning""".split()
)
# Scalar and Vector2 math of the 2D profile (runtime math.h, no libm on S31).
MATH_METHODS = set(
    """maxf minf clampf absf absi abs signf sign sqrt sin cos tan atan atan2 asin acos floorf ceilf roundf floor ceil round
lerpf lerp move_toward deg_to_rad rad_to_deg pow exp log fmod fposmod posmod snapped is_equal_approx rotate_toward lerp_angle
angle_difference ease length distance_squared_to direction_to dot cross angle angle_to angle_to_point rotated min max from_angle""".split()
)
# Several of these are also methods of String, Array, Color or other types
# (length, min, lerp...): only a Vector2 receiver or a utility call lowers to
# math.h, anything else keeps failing the export. Checked by the emitter.
VECTOR_RECEIVERS = ("Vector2", "Vector2i", "Variant")
# APP1 has no ResourceLoader: load() folds like preload() or fails the export.
LOAD_HINT = "load() só aceita caminho literal de um recurso que a cena já referencia; use preload ou o stream da cena"
RAY_FIELDS = (
    "from", "to", "collision_mask", "exclude", "collide_with_bodies",
    "collide_with_areas", "hit_from_inside", "hit_back_faces",
)
# String methods of every profile (runtime text.h): the receiver decides.
TEXT_METHODS = set(
    """length is_empty substr begins_with ends_with contains find rfind count replace to_upper strip_edges lstrip rstrip
to_int to_float pad_zeros repeat reverse split join get_slice get_slice_count is_valid_int is_valid_float format""".split()
)
# Array and Dictionary methods (runtime lists.h). size, clear, erase, duplicate,
# slice, append, filter, any and shuffle predate the header and stay in runtime.h.
LIST_METHODS = set(
    """map reduce sort sort_custom find rfind has max min sum back front pop_front pop_at insert remove_at fill reverse
pick_random keys values find_key get_or_add merge has_all""".split()
)
LIST_TYPES = set(
    "Array Dictionary PackedByteArray PackedInt32Array PackedInt64Array "
    "PackedFloat32Array PackedFloat64Array PackedStringArray PackedVector2Array "
    "PackedVector3Array PackedColorArray".split()
)

METHODS = set(
    """get_node get_node_or_null has_node get_parent get_child_count is_ancestor_of
is_inside_tree is_visible_in_tree is_queued_for_deletion get_child get_children add_child move_child queue_free instantiate get_meta has_meta
get_tree change_scene_to_file change_scene_to_packed reload_current_scene quit get_viewport get_viewport_rect get_visible_rect
hide show start stop play get_action_strength is_action_pressed
size is_empty append push_back clear erase shuffle pop_back duplicate slice filter any
normalized connect emit to_lower get file_exists open get_open_error get_as_text store_string
new parse parse_string get_data stringify clamp len randf randf_range randi_range str typeof maxi mini wrapi
randi randomize range close has_method find_child call""".split()
) | TEXT_METHODS | LIST_METHODS
# Classes que o perfil não instancia mas cujos descendentes `is` e `as` aceitam.
DERIVED = {
    "CanvasItem": ["Node2D", "Control"],
    "Node2D": ["Sprite2D", "Camera2D", "Area2D", "CollisionShape2D", "TouchScreenButton"],
    "Control": ["Label", "ColorRect", "Panel", "PanelContainer", "ScrollContainer", "GridContainer", "TextureRect",
                "MarginContainer", "VBoxContainer", "HBoxContainer", "CenterContainer", "SubViewportContainer",
                "HSeparator", "VSeparator", "Button", "TextureButton", "CheckBox", "HSlider", "ProgressBar",
                "TextureProgressBar", "NinePatchRect"],
    "BaseButton": ["Button", "TextureButton", "CheckBox"],
    "Button": ["CheckBox"],
    "Range": ["HSlider", "ProgressBar", "TextureProgressBar"],
    "Container": ["PanelContainer", "ScrollContainer", "GridContainer", "MarginContainer", "VBoxContainer",
                  "HBoxContainer", "CenterContainer", "SubViewportContainer"],
    "BoxContainer": ["VBoxContainer", "HBoxContainer"],
    "Panel": ["PanelContainer"],
}


def direct_waits(lines, tweens):
    """Fold only immediate waits. Escaping SceneTreeTimer objects need a real handle."""
    lines = list(lines)
    for i, (loc, op, d) in enumerate(lines):
        if op != "await" or not i:
            continue
        _, kind, signal = lines[i - 1]
        if kind != "get_named" or signal["target"] != d["operand"]:
            continue
        if signal["name"] == "timeout" and i >= 2:
            _, _, timer = lines[i - 2]
            if timer.get("method") != "SceneTree.create_timer" or timer["target"] != signal["source"]:
                continue
            values = args(timer["args"])
            if not 1 <= len(values) <= 3:
                continue
            lines[i - 2] = (loc, "clear_temporaries", {})
            wait = dict(d, source=values[0])
            if len(values) > 1:
                wait["timer_flags"] = values[1:]
            lines[i] = (loc, "await_timer", wait)
        elif tweens and signal["name"] == "finished" and signal["source"].endswith((":Tween", ":Variant")):
            lines[i] = (loc, "await_tween", dict(d, source=signal["source"]))
        else:
            continue
        lines[i - 1] = (loc, "clear_temporaries", {})
    return lines


def fields(s):
    # GDNC appends " folded=<expression>:type" to constants it evaluated.
    matches = [m for m in TOKEN.finditer(s) if m[1] and m[1] != "folded"]
    return {
        m[1]: s[m.end() : matches[i + 1].start() if i + 1 < len(matches) else None]
        for i, m in enumerate(matches)
    }


def args(s):
    if s == "[]":
        return []
    if not s.startswith("[") or not s.endswith("]"):
        raise ValueError(s)
    s = s[1:-1]
    start = 0
    result = []
    for m in ARG.finditer(s):
        if m[0].startswith(","):
            result.append(s[start : m.start()])
            start = m.end()
    return [unfolded(x) for x in result + [s[start:]]]


def quote(s):
    if "\0" in s:
        raise ValueError("NUL em texto")
    return json.dumps(s, ensure_ascii=False)


FOLDED = re.compile(r' folded=(?:[^"]|"[^"]*")*$')


def literal_text(c):
    """O GDNC escreve Vector2(x, y), Color(...) e afins dentro de constantes Array e
    Dictionary; fora de textos, cada um vira o marcador "@Tipo(args)" para o Project.literal."""
    out, i, quoted = [], 0, False
    while i < len(c):
        ch = c[i]
        if quoted:
            out.append(ch)
            if ch == "\\":
                out.append(c[i + 1])
                i += 2
                continue
            quoted = ch != '"'
            i += 1
            continue
        if ch == '"':
            quoted = True
            out.append(ch)
            i += 1
            continue
        m = re.match(r"(Vector2i?|Vector3|Color|Rect2)\(", c[i:])
        if m:
            j = c.index(")", i)
            out.append(quote("@" + c[i : j + 1]))
            i = j + 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def unfolded(s):
    """Drop GDNC's compile-time "folded=..." annotation from a constant token."""
    return FOLDED.sub("", s)


@dataclass
class Function:
    name: str
    params: int
    lines: list

    def guarded_argument(self):
        """Recognize a complete one-argument handler of the form 'if body is T: ...'."""
        if self.params != 1:
            return None
        ops = [op for _, op, _ in self.lines]
        if ops[:4] != ["start_block", "type_test", "if", "start_block"]:
            return None
        if ops[-3:] != ["end_block", "endif", "end_block"]:
            return None
        check = self.lines[1][2]
        if not check.get("source", "").startswith("param[3]:"):
            return None
        if not check.get("target", "").startswith("temp["):
            return None
        if self.lines[2][2].get("condition") != check["target"]:
            return None
        # Exclude outer else branches, a second independent if, or effects
        # after the guard. Nested control flow in the true branch is fine.
        depth = 0
        for op in ops[4:-3]:
            if op == "if":
                depth += 1
            elif op in ("else", "endif"):
                if not depth:
                    return None
                depth -= int(op == "endif")
        return check.get("type") if not depth else None


class Script:
    def __init__(self, path, ir):
        self.path = path
        self.members = {}
        self.functions = []
        for line in ir.splitlines():
            if line.startswith("class ") or not line.strip():
                continue
            if m := re.fullmatch(r"member\[(\d+)\] (.*?): .*", line):
                self.members[int(m[1])] = m[2]
            elif m := re.fullmatch(r"func (.+?)\((.*)\) -> .*", line):
                name = (
                    m[1]
                    if m[1] != "<anonymous lambda>"
                    else "@lambda" + str(len(self.functions))
                )
                self.functions.append(
                    Function(name, len(m[2].split(", ")) if m[2] else 0, [])
                )
            elif line.startswith("  L"):
                loc, op, *tail = line.strip().split(" ", 2)
                self.functions[-1].lines.append(
                    (loc, op, fields(tail[0] if tail else ""))
                )
            elif not line.startswith("  local["):
                raise ValueError(f"{path}: IR inesperada: {line}")
        if not self.functions:
            raise ValueError(f"{path}: script sem IR")


RENDERER = "c3d"


def renderer_query(d):
    return (d.get("method") == "RenderingServer.get_current_rendering_method"
            and d.get("base", "").endswith("=<RenderingServer>:RenderingServer")
            and d.get("args") == "[]")


def renderer_branches(lines):
    """Drop only branches guarded by a direct, constant renderer comparison."""
    active = True
    stack = []
    for i, line in enumerate(lines):
        _, op, d = line
        if op == "if":
            decision = None
            if active and i >= 2:
                _, query_op, query = lines[i-2]
                _, cmp_op, cmp = lines[i-1]
                if (query_op in ("call_method_bind", "call_method_bind_validated")
                        and renderer_query(query) and cmp_op == "binary_operator"
                        and cmp["target"] == d["condition"] and cmp["target"].startswith("temp[")
                        and cmp["left"] == query["target"] and cmp["left"].startswith("temp[")
                        and cmp["operator"] in ("==", "!=")):
                    match = re.fullmatch(r'const\[\d+\]=&?"(\w+)":String(?:Name)?', cmp["right"])
                    if match:
                        decision = (match[1] == RENDERER) == (cmp["operator"] == "==")
            stack.append((active, decision))
            if active and decision is None:
                yield line
            active = active and decision is not False
        elif op == "else":
            parent, decision = stack[-1]
            active = parent and decision is not True
            if active and decision is None:
                yield line
        elif op == "endif":
            active, decision = stack.pop()
            if active and decision is None:
                yield line
        elif active:
            yield line
    if stack:
        raise ValueError("IR incompleta na seleção do renderizador")


def immediate_rays(lines):
    """Fuse a typed create/intersect pair only when GDNC releases the query."""
    i = 0
    while i < len(lines):
        loc, op, d = lines[i]
        i += 1
        if (op in ("call_native_static", "call_native_static_validated")
                and d.get("method") == "PhysicsRayQueryParameters3D.create"
                and d["target"].startswith("temp[") and i + 1 < len(lines)):
            _, call, hit = lines[i]
            query = d["target"]
            if (call == "call_method_bind_validated"
                    and hit.get("method") == "PhysicsDirectSpaceState3D.intersect_ray"
                    and hit["args"] == f"[{query}]" and hit["base"] != query):
                end = i + 1
                _, use, data = lines[end]
                if (use == "assign" and data["source"] == hit["target"]
                        and data["target"].startswith("local[") and end + 1 < len(lines)):
                    _, use, data = lines[end + 1]
                if use == "clear_temporaries" and query in args(data["addresses"]):
                    yield loc, "direct_ray", dict(target=hit["target"], base=hit["base"], args=d["args"])
                    i += 1
                    continue
        yield loc, op, d


class Emitter:
    def __init__(self, project, script, fn):
        self.p, self.script, self.fn = project, script, fn
        self.code = []
        self.slots = {}
        self.count = 0
        self.resume = []
        self.waits = []
        self.frame_sources = {}
        self.iterators = []
        self.loops = []
        self.logical = []
        self.ternary = []

    def value_type(self, name):
        if name == "Vector3" and not self.p.spatial:
            raise ValueError("Vector3 requer o perfil APP1 3D")
        return TYPES[name]

    def singleton_call(self, owner, name, a):
        """Time e OS no APP1: o relógio do quadro e só o painel como recurso."""
        if owner == "Time" and name == "get_ticks_msec":
            return "integer(screen->nowMs)"
        if owner == "Time" and name == "get_ticks_usec":
            return "integer(screen->nowMs * 1000)"  # precisão de milissegundos
        if owner == "OS" and name == "has_feature" and len(a) == 1:
            # O painel é a única plataforma alvo: nenhum recurso do Godot 4 se aplica.
            return f'boolean(same(str({a[0]}),"celeros")||same(str({a[0]}),"s31"))'
        if owner == "Engine" and name == "is_editor_hint":
            return "boolean(false)"
        return None  # segue pelo caminho comum: Input.action_press, DisplayServer etc.

    def type_test(self, value, ty):
        """A condição de `valor is Tipo` para classe de script e classe de nó, com a
        hierarquia entre os tipos que o perfil conhece; None para tipo de valor."""
        if ty in self.p.ids:
            return f"hasScript({value},{self.p.ids[ty]})"
        if ty == "Node":
            return f"{value}.t==OBJECT"
        kinds = self.p.descendants(ty)
        if not kinds:
            return None
        return "anyType(%s,{%s})" % (value, ",".join("K_" + k for k in kinds))

    def slot(self, token):
        if token not in self.slots:
            self.slots[token] = f"f[{self.count}]"
            self.count += 1
        return self.slots[token]

    def val(self, s):
        s = unfolded(s)
        if s.startswith("nil:"):
            return "V{}"
        if s.startswith("self:"):
            return "node(me)"
        if m := SLOT.fullmatch(s):
            kind, num, ty = m.groups()
            n = int(num)
            if kind == "member":
                return f"nodes[me].v[{self.p.prop(self.script.members[n])}]"
            if kind == "param" and not 0 <= n - 3 < self.fn.params:
                raise ValueError(s)
            return self.slot((kind, n))
        if not re.match(r"const\[\d+\]=", s):
            raise ValueError(s)
        c = s.split("=", 1)[1].rsplit(":", 1)[0]
        if c in ("<Input>", "<DisplayServer>", "<GDScriptNativeClass>", "null"):
            return "V{}"
        if c == "<RenderingServer>" or (self.p.audio and c == "<AudioServer>") or self.p.spatial and c in ("<Engine>", "<PhysicsServer3D>"):
            return "V{}"
        if self.p.spatial and c == "Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0)":
            return "makeTransform()"
        if m := re.fullmatch(r"Rect2\((.*)\)", c):
            x, y, w, h = json.loads("[" + m[1] + "]")
            return f"rectangle({float(x)}f,{float(y)}f,{float(w)}f,{float(h)}f)"
        if m := re.fullmatch(r"Color\((.*)\)", c):
            values = json.loads("[" + m[1] + "]")
            if len(values) != 4:
                raise ValueError(s)
            return "rgba(" + ",".join(f"{float(v)}f" for v in values) + ")"
        if c.startswith("NodePath("):
            c = c[9:-1]
        if c.startswith("Resource("):
            refs = json.loads("[" + c[9:-1] + "]")
            if len(refs) not in (1, 2):
                raise ValueError("Resource sem caminho válido")
            uid, path = refs[0], refs[-1]
            path = self.p.data.get("aliases", {}).get(path, path)
            if path in self.p.data.get("sounds", {}):
                return f"V{{SOUND_STREAM,{self.p.data['sounds'][path]['id']}}}"
            if path in self.p.scenes:
                return f"resource({self.p.scenes[path]})"
            if path in self.p.data.get("sky_materials", {}):
                return f"V{{SKY_MATERIAL,{self.p.data['sky_materials'][path]['id']}}}"
            if self.p.spatial and path in self.p.ids:
                return f"integer({self.p.ids[path]})"
            textures = self.p.data["textures"]
            return f"integer({textures[path] if path in textures else textures[uid]})"
        if m := re.fullmatch(r"(Vector2i?)\((.*)\)", c):
            x, y = json.loads("[" + m[2] + "]")
            return f"vec({float(x)}f,{float(y)}f,{TYPES[m[1]]})"
        if m := re.fullmatch(r"Vector3\((.*)\)", c):
            if not self.p.spatial:
                raise ValueError("Vector3 requer o perfil APP1 3D")
            return self.p.literal(json.loads("[" + m[1] + "]"))
        if m := re.fullmatch(r"<(\w+)>", c):
            # Singleton (Time, OS, Engine): o emissor o reconhece pelo token da IR.
            return f'text("<{m[1]}>")'
        c = c.removeprefix("&")
        # O GDNC escreve enums como dicionário com quebras de linha escapadas.
        if c.startswith("{") and "\\n" in c and '\\"' not in c:
            c = c.replace("\\n", "\n")
        if s.rsplit(":", 1)[-1] in LIST_TYPES:
            try:
                return self.p.literal(json.loads(literal_text(c), strict=False), lists=True)
            except json.JSONDecodeError as error:
                raise ValueError(
                    "constante Array/Dictionary só aceita números, textos, booleanos, null "
                    "e outros Arrays/Dicionários literais (" + str(error) + ")"
                ) from None
        c = {"inf": "Infinity", "-inf": "-Infinity", "nan": "NaN"}.get(c, c)
        return self.p.literal(json.loads(c, strict=False))

    def line(self, op, d):
        out = self.code.append
        val = self.val

        def get(k):
            return val(d[k])

        def dest():
            return get("target")

        def store(expr):
            out(
                (dest() + "=" if not d["target"].startswith("nil:") else "")
                + expr
                + ";"
            )

        if op in (
            "start_block",
            "end_block",
            "start_for",
            "clear_address",
            "clear_temporaries",
        ):
            return
        if op in ("assign_true", "assign_false"):
            # O curinga de um match.
            store(f"boolean({str(op == 'assign_true').lower()})")
        elif op == "cast" and d["type"] in ("int", "float", "bool", "String"):
            store(f"cast({get('source')},{self.value_type(d['type'])})")
        elif op == "cast" and (test := self.type_test(get("source"), d["type"])):
            value = get("source")
            store(f"{test}?{value}:V{{}}")
        elif op in ("assign", "assign_with_conversion", "assign_default_parameter"):
            value = get("source")
            ty = d["target"].split(":", 1)[1]
            if ty in TYPES:
                value = f"cast({value},{self.value_type(ty)})"
            if op == "assign_default_parameter":
                out(f"if (argc<={int(SLOT.fullmatch(d['target'])[2]) - 3})")
            store(value)
        elif op in ("set", "get") and self.p.spatial and d["target" if op == "set" else "source"].endswith(":AnimationTree"):
            match = re.fullmatch(r'const\[\d+\]=&?"(parameters/[^"]+)":(?:StringName|String)', d["index"])
            if not match or match[1] not in self.p.tree_parameters:
                raise ValueError("AnimationTree: parâmetro desconhecido " + d["index"])
            key = self.p.prop(match[1])
            if op == "set":
                out(f"write({dest()},{key},{get('source')});")
            else:
                store(f"read({get('source')},{key})")
        elif op == "set":
            out(f"setIndex({dest()},{get('index')},{get('source')});")
        elif op == "get":
            if d["source"].endswith(":Dictionary"):
                store(f"builtin({get('source')},M_get,{{{get('index')}}})")
            else:
                store(f"getIndex({get('source')},{get('index')})")
        elif op == "get_named" or op == "get_member":
            source = d.get("source", "")
            named = op == "get_named"
            # Membro de enum é constante: o valor entra na imagem, sem dicionário em runtime.
            enum = re.fullmatch(r"const\[\d+\]=(\{.*\}):Dictionary", source) if named else None
            engine = re.fullmatch(r"const\[\d+\]=<Engine>:\w+", source) if named else None
            entries = json.loads(enum[1].replace("\\n", "\n")) if enum else {}
            if enum and d["name"] not in entries:
                raise ValueError("enum sem a chave " + d["name"])
            if enum:
                store(self.p.literal(entries[d["name"]], lists=True))
            elif engine and d["name"] == "physics_ticks_per_second":
                store("integer(TICKS)")
            elif engine and d["name"] == "time_scale":
                store("number(1.0f)")
            elif engine:
                raise ValueError("Engine." + d["name"] + " não está disponível no APP1")
            elif named and source.endswith(":Window"):
                if d["name"] != "size":
                    raise ValueError("Window." + d["name"] + " não está disponível no APP1 (tela inteira)")
                store("vec(WIDTH,HEIGHT)")
            else:
                base = get("source") if named else "node(me)"
                if named and d["name"] == "owner":
                    self.p.prop("owner")
                    store(f"node(nodes[idOf({base})].owner)")
                elif op == "get_named" and d["name"] == "paused" and d["source"].endswith(":SceneTree"):
                    store("boolean(treePaused)")
                elif op == "get_named" and d["source"].endswith(":Dictionary"):
                    store(f"builtin({base},M_get,{{text({quote(d['name'])})}})")
                elif d.get("source", "").endswith(":Tween") and d["name"] == "finished":
                    store(f"tweenSignal({base})")
                elif op == "get_named" and self.p.spatial and d["source"].endswith(":PhysicsRayQueryParameters3D"):
                    field = f"at({base},{RAY_FIELDS.index(d['name'])})"
                    store(f"copyExcludes({field})" if d["name"] == "exclude" else field)
                elif op == "get_named" and self.p.spatial and d["source"].endswith(":World3D") and d["name"] in ("space", "direct_space_state"):
                    store(f"spaceOf({base},{int(d['name'] == 'direct_space_state')})")
                elif (d["name"] in ("process_frame", "physics_frame") and d.get("source", "").endswith(":SceneTree")) or (
                    d["name"] == "frame_post_draw" and d.get("source", "").endswith(":RenderingServer")
                ):
                    self.frame_sources[d["target"]] = d["name"]
                    store("V{}")
                elif op == "get_named" and d["name"] in ("r", "g", "b", "a"):
                    shift = "rgba".index(d["name"]) * 8
                    store(f"({base}.t==COLOR?channel({base},{shift}):readAny({base},{self.p.prop(d['name'])},{quote(d['name'])}))")
                elif op == "get_named" and not d.get("source", "").endswith((":Object", ":self")):
                    store(f"readAny({base},{self.p.prop(d['name'])},{quote(d['name'])})")
                else:
                    store(f"read({base},{self.p.prop(d['name'])})")
        elif op in ("await_timer", "await_tween"):
            if self.loops:
                raise ValueError("await fora de laços")
            key = self.p.key(self.fn.name)
            index = len(self.waits) + 1
            self.waits.append(index)
            signal = "Timer" if op == "await_timer" else "Tween"
            flags = "".join(f",truth({val(arg)})" for arg in d.get("timer_flags", []))
            out(f"f[0]=integer({index}); suspend{signal}(me,{key},{get('source')},f,width{flags}); goto done; wake{index}:;")
            store("V{}")
        elif op == "await":
            frame = self.frame_sources.pop(d["operand"], None)
            if not frame or self.loops:
                raise ValueError(
                    "await requer process_frame, physics_frame ou frame_post_draw fora de laços"
                )
            key = self.p.key(self.fn.name)
            index = len(self.waits) + 1
            self.waits.append(index)
            phase = {"process_frame": "ProcessFrame", "physics_frame": "PhysicsFrame", "frame_post_draw": "PostDraw"}[frame]
            out(
                f"f[0]=integer({index}); suspendFrame(me,{key},{phase},f,width); goto done; wake{index}:;"
            )
            store("V{}")
        elif op == "set_member":
            out(f"write(node(me),{self.p.prop(d['name'])},{get('value')});")
        elif op == "set_named":
            if d["target"].endswith(":SceneTree") and d["name"] == "paused":
                out(f"treePaused=truth({get('source')});")
            elif d["target"].endswith("=<Input>:Input") and d["name"] == "mouse_mode":
                out(f"mouseMode={get('source')}.num();")
            elif self.p.spatial and d["target"].endswith(":PhysicsRayQueryParameters3D"):
                value = self.ray_mask(d["source"]) if d["name"] == "collision_mask" else get("source")
                if d["name"] == "exclude":
                    value = f"copyExcludes({value})"
                out(f"setAt({dest()},{RAY_FIELDS.index(d['name'])},{value});")
            elif d["name"] in ("r", "g", "b", "a"):
                shift = "rgba".index(d["name"]) * 8
                out(f"if({dest()}.t==COLOR)setChannel({dest()},{shift},{get('source')});"
                    f"else write({dest()},{self.p.prop(d['name'])},{get('source')});")
            elif (d["name"] in ("x", "y")
                  or (self.p.spatial and d["name"] in ("z", "origin", "basis"))
                  or (self.p.layout and d["name"] in ("position", "size", "end")
                      and d["target"].endswith((":Rect2", ":Variant")))):
                out(f"setField({dest()},{self.p.prop(d['name'])},{get('source')});")
            else:
                out(f"write({dest()},{self.p.prop(d['name'])},{get('source')});")
        elif op == "assert":
            out(f"if(!truth({get('test')}))fail(101);")
        elif op == "binary_operator":
            store(f"binary({OPS[d['operator']]},{get('left')},{get('right')})")
        elif op == "unary_operator":
            store(
                {
                    "not": f"boolean(!truth({get('operand')}))",
                    "unary-": f"binary(Mul,integer(-1),{get('operand')})",
                }[d["operator"]]
            )
        elif op == "return":
            out(f"result={get('value')}; goto done;")
        elif op == "type_test":
            if test := self.type_test(get("source"), d["type"]):
                store(f"boolean({test})")
            else:
                store(f"boolean({get('source')}.t=={self.value_type(d['type'])})")
        elif op == "jump_if_shared":
            out(f"if(!shared({get('value')})){{")
        elif op == "end_jump_if_shared":
            out("}")
        elif op in ("and_left_operand", "or_left_operand"):
            t = self.slot(("logical", len(self.logical)))
            self.logical.append(t)
            out(
                f"{t}=boolean(truth({get('operand')})); if({'!' if op.startswith('or') else ''}{t}.i){{"
            )
        elif op in ("and_right_operand", "or_right_operand"):
            out(f"{self.logical[-1]}=boolean(truth({get('operand')}));")
        elif op in ("end_and", "end_or"):
            out("}")
            store(self.logical.pop())
        elif op == "start_ternary":
            self.ternary.append(dest())
        elif op == "ternary_condition":
            out(f"if(truth({get('condition')})){{")
        elif op == "ternary_true_expr":
            out(f"{self.ternary[-1]}={get('value')};}}else{{")
        elif op == "ternary_false_expr":
            out(f"{self.ternary[-1]}={get('value')};")
        elif op == "end_ternary":
            out("}")
            self.ternary.pop()
        elif op == "store_global":
            path = d["target"].split(":", 1)[1]
            store(f"node(globals[{self.p.globals[path]}])")
        elif op.startswith("construct"):
            a = list(map(val, args(d["args"])))
            if op == "construct":
                if (
                    (self.p.spatial or d["type"] == "Array")
                    and d["type"] in ("PackedVector3Array", "Array")
                    and not a
                ):
                    store("array()")
                    return
                if d["type"] == "Rect2" and len(a) in (0, 2, 4):
                    parts = a if len(a) == 2 else [v + ".real()" for v in a]
                    store("rectangle(" + ",".join(parts) + ")")
                    return
                if d["type"] == "Color" and len(a) in (0, 3, 4):
                    store("rgba(" + ",".join(v + ".real()" for v in a) + ")")
                    return
                if self.p.spatial and d["type"] == "Vector3" and len(a) in (0, 3):
                    store("vec3(" + ",".join(v + ".real()" for v in a) + ")")
                    return
                if self.p.spatial and d["type"] == "Transform3D" and len(a) in (0,2):
                    store("makeTransform(" + ",".join(a) + ")")
                    return
                if self.p.spatial and d["type"] == "Basis" and len(a) == 3:
                    store("fromColumns(" + ",".join(a) + ")")
                    return
                if self.p.spatial and d["type"] == "Basis" and len(a) == 2:
                    store(f"axisBasis({a[0]}, {a[1]}.real())")
                    return
                ty = self.value_type(d["type"])
                if len(a) == 2 and ty in ("VEC", "IVEC"):
                    store(f"vec({a[0]}.real(),{a[1]}.real(),{ty})")
                elif len(a) <= 1:
                    store(f"cast({a[0] if a else 'V{}'},{ty})")
                else:
                    raise ValueError(d)
            elif op in (
                "construct_array",
                "construct_typed_array",
                "construct_dictionary",
            ):
                store(
                    "array("
                    + ("DICT" if op == "construct_dictionary" else "ARRAY")
                    + ")"
                )
                for x in a:
                    out(f"append({dest()},{x});")
            else:
                raise ValueError(op)
        elif op == "lambda":
            fn = self.script.functions[int(d["function_id"])]
            captured = args(d["captures"])
            if len(captured) > 1 or not fn.name.startswith("@lambda"):
                raise ValueError(d)
            store(
                f"closure(me,{self.p.key(fn.name)},{val(captured[0]) if captured else 'V{}'},{len(captured)})"
            )
        elif op in (
            "direct_ray",
            "call",
            "call_method_bind",
            "call_method_bind_validated",
            "call_builtin_type",
            "call_builtin_type_static",
            "call_native_static",
            "call_native_static_validated",
            "call_self",
            "call_utility",
            "call_gdscript_utility",
        ):
            name = d.get("function", d.get("method", "")).split(".")[-1]
            method = d.get("method", "")
            if op in ("call_gdscript_utility", "call_utility") and name == "load":
                values = args(d["args"])
                literal = re.fullmatch(r'const\[\d+\]=&?"([^"]+)":String(?:Name)?', values[0]) if len(values) == 1 else None
                if not literal:
                    raise ValueError("load() com caminho variável. " + LOAD_HINT)
                if not self.p.known_resource(literal[1]):
                    raise ValueError(f"load({quote(literal[1])}): recurso que a cena não referencia. " + LOAD_HINT)
                store(self.val(f"const[0]=Resource({quote(literal[1])}):Resource"))
                return
            if method in ("Object.emit_signal", "Object.connect"):
                values = args(d["args"])
                signal = re.fullmatch(r'const\[\d+\]=&?"(\w+)":String(?:Name)?', values[0]) if values else None
                if not signal or len(values) > 6 or (name == "connect" and len(values) != 2):
                    raise ValueError("sinal constante e até cinco argumentos, connect sem flags")
                callable_ = f"V{{CALLABLE,idOf({get('base')}),{self.p.key(signal[1])}}}"
                argv = "{" + ",".join(map(val, values[1:])) + "}"
                store(f"builtin({callable_},M_{'connect' if name == 'connect' else 'emit'},{argv})")
                return
            if method == "Input.set_mouse_mode":
                mode, = args(d["args"])
                out(f"mouseMode={val(mode)}.num();")
                return
            singleton = re.fullmatch(r"const\[\d+\]=<(\w+)>:\w+", d.get("base", ""))
            if singleton and op in ("call_method_bind_validated", "call_native_static_validated", "call_utility"):
                special = self.singleton_call(singleton[1], name, list(map(val, args(d["args"]))))
                if special is not None:
                    store(special)
                    return
            if op == "call_gdscript_utility" and name == "range" and 1 <= len(args(d["args"])) <= 3:
                store("rangeList({" + ",".join(map(val, args(d["args"]))) + "})")
                return
            if op == "call_utility" and name == "randomize":
                store("randomize()")
                return
            named = re.fullmatch(r'const\[\d+\]=&?"(\w+)":StringName', args(d["args"])[0]) if args(d["args"]) else None
            if method == "Object.has_method" and named:
                store(f"boolean({str(named[1] in self.p.functions).lower()})")
                return
            if method == "Object.call" and named:
                if named[1] not in self.p.functions:
                    raise ValueError("call() exige método de script constante")
                rest = list(map(val, args(d["args"])[1:]))
                store(f"invoke({get('base')},{self.p.key(named[1])},{{" + ",".join(rest) + "})")
                return
            if method == "Object.call_deferred" and named:
                if named[1] not in self.p.functions:
                    raise ValueError("call_deferred() exige método de script constante")
                rest = list(map(val, args(d["args"])[1:]))
                store(f"deferMethod({get('base')},{self.p.key(named[1])},{{" + ",".join(rest) + "})")
                return
            if method == "Node.get_window" and not args(d["args"]):
                store("V{}")
                return
            if method == "Node.find_child" and args(d["args"]):
                store(f"node(findChild(idOf({get('base')}),str({val(args(d['args'])[0])})))")
                return
            # set/get de propriedade por nome: o GDNC marca o nome como StringName.
            if op == "call" and name in ("set", "get") and named and d["base"].rsplit(":", 1)[-1] in ("Variant", "Node", "Object"):
                if name == "set":
                    out(f"write({get('base')},{self.p.prop(named[1])},{val(args(d['args'])[1])});")
                    store("V{}")
                else:
                    store(f"read({get('base')},{self.p.prop(named[1])})")
                return
            if op == "call_builtin_type" and d.get("type", "").startswith("Vector3") and not self.p.spatial:
                raise ValueError("Vector3 requer o perfil APP1 3D")
            if op == "call_builtin_type" and name == "call" and d.get("type") == "Callable":
                store("callCallable(" + get("base") + ",{" + ",".join(map(val, args(d["args"]))) + "})")
                return
            if method == "Input.get_action_raw_strength":
                name = "get_action_strength"  # APP1 actions are digital.
            if self.p.spatial and op == "call_utility" and name == "print" and len(args(d["args"])) == 1:
                name = "print_debug"
            if method in ("Node.create_tween", "SceneTree.create_tween"):
                owner = get("base") if method == "Node.create_tween" else "V{}"
                store(f"createTween({owner})")
                return
            if method == "Tween.tween_property" or (self.p.tweens and op == "call" and name == "tween_property" and name not in self.p.functions):
                values = args(d["args"])
                prop = re.fullmatch(r'const\[\d+\]=NodePath\("(\w+)"\):NodePath', values[1]) if len(values) == 4 else None
                if not prop:
                    raise ValueError("tween_property exige propriedade simples e constante")
                slot = self.p.prop(prop[1])
                store(f"tweenProperty({get('base')},{val(values[0])},{slot},{val(values[2])},{val(values[3])}.real())")
                return
            if method in ("PropertyTweener.set_trans", "PropertyTweener.set_ease",
                          "Tween.set_trans", "Tween.set_ease"):
                value, = args(d["args"])
                store(f"tweenMode({get('base')},{int(name == 'set_ease')},{val(value)}.num())")
                return
            if method == "Tween.set_pause_mode" or (self.p.tweens and op == "call" and name == "set_pause_mode" and name not in self.p.functions):
                value, = args(d["args"])
                store(f"tweenPauseMode({get('base')},{val(value)}.num())")
                return
            if method in ("Tween.kill", "Tween.is_running", "Tween.is_valid"):
                store(f"tweenStatus({get('base')},{int(name == 'kill')})")
                return
            if (d.get("base", "").endswith("=<Input>:Input")
                    and d.get("method") in ("Input.get_connected_joypads", "Input.vibrate_handheld",
                                            "Input.start_joy_vibration", "Input.stop_joy_vibration")):
                # The APP1 frame exposes touch contacts, no controller or haptic device.
                if name == "get_connected_joypads":
                    store("array()")
                else:
                    print(f"APP1: Input.{name} sem efeito, saída de vibração indisponível")
                    store("V{}")
                return
            if d.get("method") == "SceneTree.call_group":
                values = args(d["args"])
                method = re.fullmatch(r'const\[\d+\]=&?"(\w+)":String(?:Name)?', values[1]) if len(values) >= 2 else None
                if not method or method[1] not in self.p.functions or len(values) > 7:
                    raise ValueError("call_group exige método de script constante e até cinco argumentos")
                argv = "{" + ",".join(map(val, values[2:])) + "}"
                store(f"callGroup({val(values[0])},{self.p.key(method[1])},{argv})")
                return
            if d.get("method") == "Object.set_deferred":
                values = args(d["args"])
                prop = re.fullmatch(r'const\[\d+\]=&?"(\w+)":String(?:Name)?', values[0]) if values else None
                if not prop or len(values) != 2:
                    raise ValueError("set_deferred exige nome de propriedade constante e valor")
                slot = self.p.prop(prop[1])
                store(f"deferValue({get('base')},{slot},{val(values[1])})")
                return
            if renderer_query(d):
                # APP1 uses its own software rasterizer on every target board.
                store(self.p.literal(RENDERER))
                return
            if name == "size" and re.fullmatch(r"const\[\d+\]=\{.*\}:Dictionary", d.get("base", "")):
                # GDNC represents named enum dictionaries with escaped line breaks.
                literal = d["base"].split("=", 1)[1].rsplit(":", 1)[0]
                entries = json.loads(literal.replace(r"\n", "\n"))
                store(f"integer({len(entries)})")
                return
            if self.p.spatial and (op == "direct_ray" or d.get("method") == "PhysicsRayQueryParameters3D.create"):
                values = args(d["args"])
                if not 2 <= len(values) <= 4:
                    raise ValueError(d)
                parts = [self.ray_mask(x) if i == 2 else val(x) for i, x in enumerate(values)]
                if op == "direct_ray":
                    store("directRay(" + ",".join([get("base"), *parts]) + ")")
                else:
                    store("rayParameters(" + ",".join(parts) + ")")
                return
            a = list(map(val, args(d["args"])))
            base = get("base") if "base" in d else "node(me)"
            if len(a) > 5:
                raise ValueError("mais de cinco argumentos")
            if name == "call_deferred" and a:
                raise ValueError("APP1 aceita Callable.call_deferred() sem argumentos")
            if name == "new" and "<GDScriptNativeClass>" in d.get("base", ""):
                kind = d["target"].rsplit(":", 1)[-1]
                if self.p.spatial and kind == "PhysicsRayQueryParameters3D" and not a:
                    store("rayParameters(vec3(),vec3())")
                    return
                if self.p.spatial and kind == "AStar3D" and not a:
                    store("createAStar()")
                    return
                if kind in self.p.ctors and not a:
                    store(f"node(instantiate({self.p.ctors[kind]}))")
                    return
                if kind != "JSON":
                    raise ValueError("construtor nativo " + kind)
            if op == "call_self" and name == self.fn.name:
                if len(a) != self.fn.params:
                    raise ValueError(d)
                step = len(self.resume) + 1
                self.resume.append(step)
                out("if(depth>=MAX_DEPTH){ fail(12);goto done; }")
                out(f"f[0]=integer({step});")
                for i, x in enumerate(a):
                    out(f"f[width+{i + 1}]={x};")
                out(f"++depth; f+=width; goto enter; resume{step}:;")
                store("result")
            else:
                argv = "{" + ",".join(a) + "}"
                if op == "call_self" or (op == "call" and name in self.p.functions):
                    if name not in self.p.functions:
                        raise ValueError(name)
                    if op == "call" and name in METHODS:
                        ids = [
                            i
                            for i, s in enumerate(self.p.scripts, 1)
                            if any(f.name == name for f in s.functions)
                        ]
                        cond = "||".join(
                            f"nodes[idOf({base})].script=={i}" for i in ids
                        )
                        store(
                            f"(({cond})?invoke({base},{self.p.key(name)},{argv}):builtin({base},M_{name},{argv}))"
                        )
                    else:
                        store(f"invoke({base},{self.p.key(name)},{argv})")
                elif name in self.p.methods:
                    receiver = d.get("base", "").rsplit(":", 1)[-1]
                    # length também é de String; max e min também são de Array.
                    shared = ((name == "length" and receiver == "String") or (name in ("max", "min") and receiver == "Array")
                              or (name == "lerp" and receiver == "Color"))
                    if not self.p.spatial and name in MATH_METHODS and receiver not in ("", *VECTOR_RECEIVERS) and not shared:
                        raise ValueError("chamada " + name + " em " + receiver)
                    store(f"builtin({base},M_{name},{argv})")
                else:
                    raise ValueError(f"{singleton[1]}.{name} sem suporte no APP1" if singleton else "chamada " + name)
        elif op in ("for_list_assignment", "for_range_assignment"):
            i = len(self.iterators)
            it = [self.slot(("loop", i, k)) for k in range(4)]
            self.iterators.append(it)
            seq, idx, stop, step = it
            if op == "for_range_assignment":
                out(
                    f"{seq}={{}};{idx}={get('from')};{stop}={get('to')};{step}={get('step')};"
                )
            else:
                # Um Dictionary itera as chaves: um par por passo.
                out(
                    f"{seq}={get('list')};{idx}=integer(0);{stop}=integer(length({seq}));"
                    f"{step}={seq}.t==DICT?integer(2):integer(1);"
                )
        elif op == "start_while_condition":
            # GDNC emits the condition as instructions. Re-run them on
            # every iteration, including after continue.
            self.loops.append("condition")
            out("while(!error){if(!budget--){fail(13);goto done;}")
        elif op == "while":
            if self.loops[-1] != "condition":
                raise ValueError(op)
            self.loops[-1] = "while"
            out(f"if(!truth({get('condition')}))break;")
        elif op == "for":
            self.loops.append("for")
            seq, idx, stop, step = self.iterators[-1]
            out(
                f"for(;!error && ({step}.i>0?{idx}.i<{stop}.i:{idx}.i>{stop}.i);{idx}=binary(Add,{idx},{step})){{"
            )
            out(f"if(!budget-- || !{step}.i){{fail(13);goto done;}}")
            out(f"{get('variable')}={seq}.t==ARRAY||{seq}.t==DICT?at({seq},{idx}.i):{idx};")
        elif op in ("continue", "break") and self.loops:
            out(op + ";")
        else:
            raise ValueError(op)

    def ray_mask(self, token):
        # GDNC prints the Godot default layer mask as an unsigned literal.
        m = re.fullmatch(r"const\[\d+\]=(\d+):int", token)
        if m and 2**31 <= int(m[1]) < 2**32:
            return f"integer({int(m[1]) - 2**32})"
        return self.val(token)

    def emit(self):
        self.count = 1
        self.errors = []
        for i in range(self.fn.params):
            self.slot(("param", i + 3))
        lines = self.fn.lines
        if any(renderer_query(d) for _, _, d in lines):
            lines = list(renderer_branches(lines))
        if self.p.spatial:
            lines = immediate_rays(lines)
        if self.p.frames:
            lines = direct_waits(lines, self.p.tweens)
        for loc, op, d in lines:
            try:
                if self.frame_sources and op != "await":
                    raise ValueError("leitura do sinal de quadro fora de await")
                if op == "if":
                    self.code.append(f"if(truth({self.val(d['condition'])})){{")
                elif op == "else":
                    self.code.append("}else{")
                elif op == "endif":
                    self.code.append("}")
                elif op in ("endfor", "endwhile"):
                    if self.loops.pop() != op[3:]:
                        raise ValueError(op)
                    self.code.append("}")
                    if op == "endfor":
                        self.iterators.pop()
                else:
                    self.line(op, d)
            except (ValueError, IndexError, KeyError) as e:
                # A linha recusada não esconde as seguintes: cada uma entra no
                # relatório e o app não é gerado enquanto houver alguma.
                self.errors.append(f"{self.script.path}:{loc} {self.fn.name} {op} {d}: {e}")
                self.code.append("fail(90);")
        if not self.errors and (self.loops or self.iterators or self.logical or self.ternary):
            raise ValueError("IR incompleta")
        if self.errors:
            raise ValueError("\n".join(self.errors))
        output = [f"constexpr int width={self.count};", "V result{};"]
        if self.resume:
            output += [
                "static V frames[width*(MAX_DEPTH+1)]; V* f=frames; int depth=0;"
            ]
        else:
            output += ["V* f=reserve(width); if(!f)return {};"]
        if self.waits:
            if self.resume or self.count > 96:
                raise ValueError("await com recursão ou mais de 96 variáveis")
            output.append(
                "if(argc<0){for(int i=0;i<width;++i) f[i]=argv[i]; switch(f[0].i){"
            )
            output.extend(f"case {i}:goto wake{i};" for i in self.waits)
            output.append("default:fail(88);goto done;}}")
        output += [f"f[{i + 1}]=argv[{i}];" for i in range(self.fn.params)]
        if self.resume:
            output += ["enter: result={};"]
        output += self.code + ["done:;"]
        if self.resume:
            output += ["if(depth){--depth; f-=width; switch(f[0].i){"]
            output += [f"case {i}:goto resume{i};" for i in self.resume]
            output += ["}}"]
        else:
            output += ["release(width);"]
        output += ["return result;"]
        return "\n".join(output)
