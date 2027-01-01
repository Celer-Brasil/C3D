"""GDScript restrito -> C++ para CLRN. Simbolos gerados, literais e constantes do Godot validados."""
import ast
from dataclasses import dataclass, field
from graphlib import TopologicalSorter, CycleError
import math
import posixpath
import re

from .events import Events, Signal

TYPES = {"float": "float", "int": "int64_t", "bool": "bool", "void": "void"}
VECTORS = {"Vector2": 2, "Vector3": 3}
TYPES.update(Vector2="GDVector", Vector3="GDVector", Node3D="int")
TYPES.update(AStar3D="GDAStar", PackedVector3Array="GDPath")
DIRECTIONS = {"ZERO": [0, 0, 0], "ONE": [1, 1, 1], "RIGHT": [1, 0, 0], "LEFT": [-1, 0, 0],
              "UP": [0, 1, 0], "DOWN": [0, -1, 0], "FORWARD": [0, 0, -1], "BACK": [0, 0, 1]}
MATH = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
AXES = {("left", "right"): "axisX", ("up", "down"): "axisZ"}
DIRECTIONS_INPUT = {"left": "-axisX", "right": "axisX", "up": "-axisZ", "down": "axisZ"}
POSITION = {"x": ("y", "-", 0), "y": ("z", "", 1), "z": ("x", "-", 2)}
CALLBACKS = ("_ready", "_physics_process", "_process")


def sequence(prefix, start, names):
    """PREFIXO_A = inicio, PREFIXO_B = inicio + 1..., na ordem do enum do Godot."""
    return {prefix + name: start + i for i, name in enumerate(names.split())}


# Constantes inteiras do Godot 4.8 (@GlobalScope e Classe.MEMBRO). Os valores sao conferidos
# com o proprio engine em tests/godot_gdscript_parity.py; KEY_A..Z e KEY_0..9 seguem a ASCII.
GLOBAL_CONSTANTS = {
    "OK": 0, "FAILED": 1, "CLOCKWISE": 0, "COUNTERCLOCKWISE": 1,
    "KEY_NONE": 0, "KEY_PLUS": 43, "KEY_MINUS": 45, "KEY_EQUAL": 61,
    **sequence("KEY_", 4194304, "SPECIAL ESCAPE TAB BACKTAB BACKSPACE ENTER KP_ENTER INSERT DELETE PAUSE PRINT SYSREQ "
               "CLEAR HOME END LEFT UP RIGHT DOWN PAGEUP PAGEDOWN SHIFT CTRL META ALT CAPSLOCK NUMLOCK SCROLLLOCK"),
    **sequence("KEY_", 4194370, "MENU HYPER"), "KEY_HELP": 4194373,
    **sequence("KEY_", 4194376, "BACK FORWARD STOP REFRESH"),
    **sequence("KEY_LAUNCH", 4194400, "0 1 2 3 4 5 6 7 8 9 A B C D E F"),
    **sequence("KEY_", 4194416, "GLOBE KEYBOARD"),
    **sequence("KEY_KP_", 4194433, "MULTIPLY DIVIDE SUBTRACT PERIOD ADD 0 1 2 3 4 5 6 7 8 9"),
    **{"KEY_" + c: ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"},
    **{"KEY_F" + str(i): 4194331 + i for i in range(1, 36)},
    **{"KEY_MASK_" + k: 1 << b for k, b in (("CMD_OR_CTRL", 24), ("SHIFT", 25), ("ALT", 26), ("META", 27),
                                            ("CTRL", 28), ("KPAD", 29))},
    **sequence("KEY_LOCATION_", 0, "UNSPECIFIED LEFT RIGHT"),
    **sequence("MOUSE_BUTTON_", 0, "NONE LEFT RIGHT MIDDLE WHEEL_UP WHEEL_DOWN WHEEL_LEFT WHEEL_RIGHT "
               "XBUTTON1 XBUTTON2"),
    "MOUSE_BUTTON_MASK_LEFT": 1, "MOUSE_BUTTON_MASK_RIGHT": 2, "MOUSE_BUTTON_MASK_MIDDLE": 4,
    **sequence("JOY_BUTTON_", 0, "A B X Y BACK GUIDE START LEFT_STICK RIGHT_STICK LEFT_SHOULDER RIGHT_SHOULDER "
               "DPAD_UP DPAD_DOWN DPAD_LEFT DPAD_RIGHT MISC1 PADDLE1 PADDLE2 PADDLE3 PADDLE4 TOUCHPAD "
               "MISC2 MISC3 MISC4 MISC5 MISC6"),
    "JOY_AXIS_INVALID": -1, **sequence("JOY_AXIS_", 0, "LEFT_X LEFT_Y RIGHT_X RIGHT_Y TRIGGER_LEFT TRIGGER_RIGHT"),
    **sequence("TYPE_", 0, "NIL BOOL INT FLOAT STRING VECTOR2 VECTOR2I RECT2 RECT2I VECTOR3 VECTOR3I TRANSFORM2D "
               "VECTOR4 VECTOR4I PLANE QUATERNION AABB BASIS TRANSFORM3D PROJECTION COLOR STRING_NAME NODE_PATH RID "
               "OBJECT CALLABLE SIGNAL DICTIONARY ARRAY PACKED_BYTE_ARRAY PACKED_INT32_ARRAY PACKED_INT64_ARRAY "
               "PACKED_FLOAT32_ARRAY PACKED_FLOAT64_ARRAY PACKED_STRING_ARRAY PACKED_VECTOR2_ARRAY "
               "PACKED_VECTOR3_ARRAY PACKED_COLOR_ARRAY PACKED_VECTOR4_ARRAY"),
    **sequence("ERR_", 2, "UNAVAILABLE UNCONFIGURED UNAUTHORIZED"), "ERR_OUT_OF_MEMORY": 6,
    **sequence("ERR_", 7, "FILE_NOT_FOUND FILE_BAD_DRIVE FILE_BAD_PATH FILE_NO_PERMISSION FILE_ALREADY_IN_USE "
               "FILE_CANT_OPEN FILE_CANT_WRITE FILE_CANT_READ FILE_UNRECOGNIZED FILE_CORRUPT "
               "FILE_MISSING_DEPENDENCIES FILE_EOF CANT_OPEN CANT_CREATE QUERY_FAILED ALREADY_IN_USE LOCKED "
               "TIMEOUT CANT_CONNECT CANT_RESOLVE CONNECTION_ERROR CANT_ACQUIRE_RESOURCE CANT_FORK INVALID_DATA "
               "INVALID_PARAMETER ALREADY_EXISTS DOES_NOT_EXIST DATABASE_CANT_READ DATABASE_CANT_WRITE "
               "COMPILATION_FAILED METHOD_NOT_FOUND LINK_FAILED SCRIPT_FAILED CYCLIC_LINK INVALID_DECLARATION "
               "DUPLICATE_SYMBOL PARSE_ERROR BUSY SKIP HELP BUG PRINTER_ON_FIRE"),
    **sequence("SIDE_", 0, "LEFT TOP RIGHT BOTTOM"),
    **sequence("CORNER_", 0, "TOP_LEFT TOP_RIGHT BOTTOM_RIGHT BOTTOM_LEFT"),
    **sequence("HORIZONTAL_ALIGNMENT_", 0, "LEFT CENTER RIGHT FILL"),
    **sequence("VERTICAL_ALIGNMENT_", 0, "TOP CENTER BOTTOM FILL"),
    **sequence("EULER_ORDER_", 0, "XYZ XZY YXZ YZX ZXY ZYX"),
}
# Membros de enums de classes 3D usuais, acessados como Classe.MEMBRO.
CLASS_ENUMS = {
    "Vector3": {"AXIS_X": 0, "AXIS_Y": 1, "AXIS_Z": 2}, "Vector3i": {"AXIS_X": 0, "AXIS_Y": 1, "AXIS_Z": 2},
    "Vector2": {"AXIS_X": 0, "AXIS_Y": 1}, "Vector2i": {"AXIS_X": 0, "AXIS_Y": 1},
    "Object": {"CONNECT_" + k: 1 << b for k, b in (("DEFERRED", 0), ("PERSIST", 1), ("ONE_SHOT", 2),
                                                   ("REFERENCE_COUNTED", 3), ("APPEND_SOURCE_OBJECT", 4))},
    "Node": {**sequence("PROCESS_MODE_", 0, "INHERIT PAUSABLE WHEN_PAUSED ALWAYS DISABLED"),
             **sequence("INTERNAL_MODE_", 0, "DISABLED FRONT BACK"),
             "DUPLICATE_SIGNALS": 1, "DUPLICATE_GROUPS": 2, "DUPLICATE_SCRIPTS": 4, "DUPLICATE_USE_INSTANTIATION": 8,
             "DUPLICATE_DEFAULT": 15, "DUPLICATE_INTERNAL_STATE": 16},
    "Node3D": sequence("ROTATION_EDIT_MODE_", 0, "EULER QUATERNION BASIS"),
    "Timer": sequence("TIMER_PROCESS_", 0, "PHYSICS IDLE"),
    "Area3D": sequence("SPACE_OVERRIDE_", 0, "DISABLED COMBINE COMBINE_REPLACE REPLACE REPLACE_COMBINE"),
    "CollisionObject3D": sequence("DISABLE_MODE_", 0, "REMOVE MAKE_STATIC KEEP_ACTIVE"),
    "CharacterBody3D": {**sequence("MOTION_MODE_", 0, "GROUNDED FLOATING"),
                        **sequence("PLATFORM_ON_LEAVE_", 0, "ADD_VELOCITY ADD_UPWARD_VELOCITY DO_NOTHING")},
    "RigidBody3D": {**sequence("CENTER_OF_MASS_MODE_", 0, "AUTO CUSTOM"),
                    **sequence("DAMP_MODE_", 0, "COMBINE REPLACE"), **sequence("FREEZE_MODE_", 0, "STATIC KINEMATIC")},
    "GeometryInstance3D": {**sequence("SHADOW_CASTING_SETTING_", 0, "OFF ON DOUBLE_SIDED SHADOWS_ONLY"),
                           **sequence("GI_MODE_", 0, "DISABLED STATIC DYNAMIC"),
                           **sequence("VISIBILITY_RANGE_FADE_", 0, "DISABLED SELF DEPENDENCIES")},
    "Light3D": sequence("PARAM_", 0, "ENERGY INDIRECT_ENERGY VOLUMETRIC_FOG_ENERGY SPECULAR RANGE SIZE ATTENUATION "
                       "SPOT_ANGLE SPOT_ATTENUATION SHADOW_MAX_DISTANCE SHADOW_SPLIT_1_OFFSET SHADOW_SPLIT_2_OFFSET "
                       "SHADOW_SPLIT_3_OFFSET SHADOW_FADE_START SHADOW_NORMAL_BIAS SHADOW_BIAS SHADOW_PANCAKE_SIZE "
                       "SHADOW_OPACITY SHADOW_BLUR TRANSMITTANCE_BIAS INTENSITY CONTACT_SHADOW_BLUR MAX"),
    "DirectionalLight3D": {**sequence("SHADOW_", 0, "ORTHOGONAL PARALLEL_2_SPLITS PARALLEL_4_SPLITS"),
                           **sequence("SKY_MODE_", 0, "LIGHT_AND_SKY LIGHT_ONLY SKY_ONLY")},
    "Camera3D": {**sequence("PROJECTION_", 0, "PERSPECTIVE ORTHOGONAL FRUSTUM"),
                 **sequence("KEEP_", 0, "WIDTH HEIGHT")},
    "Input": sequence("MOUSE_MODE_", 0, "VISIBLE HIDDEN CAPTURED CONFINED CONFINED_HIDDEN MAX"),
    "Tween": {**sequence("TRANS_", 0, "LINEAR SINE QUINT QUART QUAD EXPO ELASTIC CUBIC CIRC BOUNCE BACK SPRING"),
              **sequence("EASE_", 0, "IN OUT IN_OUT OUT_IN"), **sequence("TWEEN_PROCESS_", 0, "PHYSICS IDLE"),
              **sequence("TWEEN_PAUSE_", 0, "BOUND STOP PROCESS")},
    "BaseButton": sequence("ACTION_MODE_", 0, "BUTTON_PRESS BUTTON_RELEASE"),
    "PathFollow3D": sequence("ROTATION_", 0, "NONE Y XY XYZ ORIENTED"),
    "AudioStreamPlayer": sequence("MIX_TARGET_", 0, "STEREO SURROUND CENTER"),
    "AudioStreamPlayer3D": {**sequence("ATTENUATION_", 0, "INVERSE_DISTANCE INVERSE_SQUARE_DISTANCE LOGARITHMIC "
                                        "DISABLED"),
                            **sequence("DOPPLER_TRACKING_", 0, "DISABLED IDLE_STEP PHYSICS_STEP")},
    "Label3D": {**sequence("ALPHA_CUT_", 0, "DISABLED DISCARD OPAQUE_PREPASS HASH"), "FLAG_SHADED": 0,
                "FLAG_DOUBLE_SIDED": 1, "FLAG_DISABLE_DEPTH_TEST": 2, "FLAG_FIXED_SIZE": 3, "FLAG_MAX": 4},
    "SpriteBase3D": {**sequence("ALPHA_CUT_", 0, "DISABLED DISCARD OPAQUE_PREPASS HASH"), "FLAG_TRANSPARENT": 0,
                     "FLAG_SHADED": 1, "FLAG_DOUBLE_SIDED": 2, "FLAG_DISABLE_DEPTH_TEST": 3, "FLAG_FIXED_SIZE": 4,
                     "FLAG_MAX": 5},
    "Decal": sequence("TEXTURE_", 0, "ALBEDO NORMAL ORM EMISSION MAX"),
    "ReflectionProbe": {**sequence("AMBIENT_", 0, "DISABLED ENVIRONMENT COLOR"),
                        **sequence("UPDATE_", 0, "ONCE ALWAYS")},
    "SceneTree": {"GROUP_CALL_DEFAULT": 0, "GROUP_CALL_REVERSE": 1, "GROUP_CALL_DEFERRED": 2, "GROUP_CALL_UNIQUE": 4},
}
# Funcoes globais numericas: molde C++ com {n} por argumento, tipos e resultado. Um molde que
# repete {0} exige um argumento sem chamadas, para nao avaliar a expressao duas vezes.
FUNCTIONS = {
    "absi": ("(({0}) < 0 ? int64_t(uint64_t(0) - uint64_t({0})) : ({0}))", ["int"], "int"),
    "sqrt": ("root({0})", ["float"], "float"),
    "floor": ("float(floorInt({0}))", ["float"], "float"),
    "ceil": ("float(ceilInt({0}))", ["float"], "float"),
    "round": ("(({0}) >= 0.0f ? float(floorInt(({0}) + 0.5f)) : -float(floorInt(-({0}) + 0.5f)))", ["float"], "float"),
    "floori": ("int64_t(floorInt({0}))", ["float"], "int"),
    "ceili": ("int64_t(ceilInt({0}))", ["float"], "int"),
    "roundi": ("int64_t(({0}) >= 0.0f ? floorInt(({0}) + 0.5f) : -floorInt(-({0}) + 0.5f))", ["float"], "int"),
    "signf": ("(({0}) > 0.0f ? 1.0f : ({0}) < 0.0f ? -1.0f : 0.0f)", ["float"], "float"),
    "signi": ("(({0}) > 0 ? int64_t(1) : ({0}) < 0 ? int64_t(-1) : int64_t(0))", ["int"], "int"),
    "deg_to_rad": ("(({0}) * 0.017453292f)", ["float"], "float"),
    "rad_to_deg": ("(({0}) * 57.295776f)", ["float"], "float"),
    "is_zero_approx": ("(size({0}) < 1e-5f)", ["float"], "bool"),
    "is_equal_approx": ("(({0}) == ({1}) || size(({0}) - ({1})) < max(1e-5f, 1e-5f * size({0})))", ["float", "float"],
                        "bool"),
}
# abs, sign, clamp, min e max escolhem a versao int ou float pelo primeiro argumento; lerp
# tambem aceita vetores. O metodo do script com o mesmo nome tem prioridade, como no Godot.
GENERIC = {"abs": ("absi", "absf"), "sign": ("signi", "signf"), "clamp": ("clampi", "clampf"),
           "min": ("mini", "minf"), "max": ("maxi", "maxf"), "lerp": ("lerpf", "lerpf")}
MATCH, ENUM = "__c3d_match_", "c3d_enum"


@dataclass(frozen=True)
class Value:
    code: str
    kind: str
    writable: bool = False

    def as_type(self, kind):
        if kind == self.kind or kind == "auto" and self.kind != "void":
            return self.code
        if kind == "float" and self.kind == "int":
            return f"float({self.code})"
        raise ValueError(f"esperado {kind}, recebido {self.kind}")


def number(n):
    if type(n) not in (float, int) or abs(n) > 1e6 or not math.isfinite(n):
        raise ValueError("literal fora do intervalo")
    return f"({float(n)!r}f)"


def literal(n):
    if isinstance(n, list) and len(n) in (2, 3):
        return vector("Vector" + str(len(n)), [number(v) for v in n])
    if type(n) is bool:
        return Value("true" if n else "false", "bool")
    code = number(n)
    return Value(f"int64_t({n})", "int") if type(n) is int else Value(code, "float")


def vector(kind, components):
    if len(components) != VECTORS[kind]:
        raise ValueError("dimensao invalida para " + kind)
    return Value("GDVector{" + ", ".join(components + ["0.0f"] * (3 - len(components))) + "}", kind)


def annotation(node, default, enums=()):
    if node is None:
        return default
    if isinstance(node, ast.Name) and node.id in ("float", "int", "bool", *VECTORS, "PackedVector3Array", default):
        return node.id
    if isinstance(node, ast.Name) and node.id in enums:
        return "int"
    raise ValueError("use float, int, bool, Vector2 ou Vector3")


def arithmetic(left, op, right):
    if left.kind in VECTORS or right.kind in VECTORS:
        if left.kind == right.kind and isinstance(op, (ast.Add, ast.Sub)):
            return Value(f"({left.code} {MATH[type(op)]} {right.code})", left.kind)
        if isinstance(op, ast.Mult):
            if right.kind in VECTORS:
                left, right = right, left
            return Value(f"({left.code} * {right.as_type('float')})", left.kind)
        raise ValueError("use vetores da mesma dimensao ou multiplique por um escalar")
    if type(op) not in MATH or {left.kind, right.kind} - {"float", "int"}:
        raise ValueError("use +, - e * com numeros")
    # Aritmetica modular evita overflow de inteiros com sinal no C++.
    if left.kind == right.kind == "int":
        return Value(f"int64_t(uint64_t({left.code}) {MATH[type(op)]} uint64_t({right.code}))", "int")
    return Value(f"({left.code} {MATH[type(op)]} {right.code})", "float")


def comment_free(raw):
    """Corta o comentario, preservando o # dentro de strings."""
    quote, i = "", 0
    while i < len(raw):
        char = raw[i]
        if quote:
            if char == "\\":
                i += 1
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "#":
            return raw[:i].rstrip()
        i += 1
    return raw.rstrip()


def without_self(tree):
    """self.campo equivale a campo em GDScript."""

    class This(ast.NodeTransformer):
        def visit_Attribute(self, node):
            self.generic_visit(node)
            if isinstance(node.value, ast.Name) and node.value.id == "self":
                return ast.copy_location(ast.Name(id=node.attr, ctx=node.ctx), node)
            return node

    return This().visit(tree)


def branch(state, i, raw, indent, text):
    """Um cabecalho de ramo de match vira if, elif ou else do Python."""
    key = f"{MATCH}{state[0]}"
    head = text[:-1].strip()
    if not text.endswith(":") or head.startswith(("[", "{")) or re.search(r"\bvar\b", head):
        raise SyntaxError("match suporta literais, constantes e expressoes simples", ("", i, 1, raw))
    parts, depth, start = [], 0, 0
    for k, char in enumerate(head):
        depth += (char in "([{") - (char in ")]}")
        if char == "," and not depth:
            parts.append(head[start:k])
            start = k + 1
    patterns = [p.strip() for p in parts + [head[start:]]]
    if "_" in patterns:
        if patterns != ["_"] or not state[3]:
            raise SyntaxError("use _ sozinho como ultimo ramo do match", ("", i, 1, raw))
        return indent + "else:"
    # O sujeito e avaliado uma vez, no primeiro ramo, como no Godot.
    subject = f"{key}(({state[4]}))" if not state[3] else key
    state[3] += 1
    terms = [f"{subject} == ({patterns[0]})"] + [f"{key} == ({p})" for p in patterns[1:]]
    return f"{indent}{'if' if state[3] == 1 else 'elif'} {' or '.join(terms)}:"


def parse(source):
    # A AST preserva linhas e blocos. Cada no e validado antes de emitir codigo.
    if "__c3d_" in source:
        raise ValueError("o prefixo __c3d_ e reservado")
    lines, declarations, closes, matchers, open_enum = [], {}, "", [], None
    for i, raw in enumerate(source.splitlines(), 1):
        if open_enum:
            # O corpo de um enum com varias linhas volta para a linha da declaracao.
            body = comment_free(raw)
            lines.append("")
            if "}" in body:
                declarations[open_enum[0]] = "enum"
                text = (open_enum[2] + " " + body.partition("}")[0]).strip()
                lines[open_enum[0] - 1] = f"{open_enum[1]}: {ENUM} = {text!r}"
                open_enum = None
            else:
                open_enum[2] += " " + body.strip()
            continue
        if closes:
            # As linhas de uma string com varias linhas (docstring) passam intactas.
            lines.append(raw)
            if closes in raw:
                closes = ""
            continue
        line = comment_free(raw)
        indent = line[:len(line) - len(line.lstrip())]
        text = line.strip()
        quoted = next((q for q in ('"""', "'''") if text.startswith(q) and text.count(q) == 1), "")
        if quoted:
            closes = quoted
            lines.append(raw)
            continue
        while matchers and text and len(indent) <= matchers[-1][1]:
            matchers.pop()
        if matchers and text:
            state = matchers[-1]
            if state[2] is None:
                state[2] = indent
            if indent == state[2]:
                lines.append(branch(state, i, raw, indent, text))
                continue
        line = re.sub(r"^@export_(?:range|enum)\([^)]*\)\s+var ", "@export var ", line)
        signal = re.fullmatch(r"signal\s+(\w+)\s*(\(.*\))?", line)
        if signal:
            declarations[i] = "signal"
            line = f"def {signal[1]}{signal[2] or '()'}: pass"
        if re.fullmatch(r"@export var \w+\s*:\s*PackedScene|var \w+\s*:\s*MeshInstance3D", line):
            line += " = None"
        empty = re.fullmatch(r"(\s*(?:@export )?var\s+\w+\s*:\s*)(bool|int|float|Vector2|Vector3)", line)
        if empty:
            line += " = " + {"bool": "false", "int": "0", "float": "0.0", "Vector2": "Vector2.ZERO", "Vector3": "Vector3.ZERO"}[empty[2]]
        found = re.fullmatch(r'(\s*)(@export var|@onready var|var|const)\s+(\w+)\s*(?::\s*(\w*)\s*)?=\s*(.+)', line)
        if found:
            indent, kind, name, hint, value = found.groups()
            declarations[i] = kind
            if kind == "@onready var":
                path = re.fullmatch(r'\$(?:"([^"]+)"|([\w/]+))|get_node\("([^"]+)"\)', value)
                if not path:
                    raise SyntaxError("use $ ou get_node com caminho literal", ("", i, 1, raw))
                value = repr(next(x for x in path.groups() if x))
            line = f"{indent}{name}: {hint or 'auto'} = {value}"
        elif line.startswith("func "):
            line = "def " + line[5:]
        elif line.startswith("extends "):
            line = "extends_" + line[8:]
        elif re.fullmatch(r"class_name \w+|@tool|@icon\(.*\)|@export_(?:group|subgroup|category)\b.*", line):
            line = ""
        found = re.fullmatch(r"\s*enum\s*(\w+)?\s*\{(.*)", line)
        if found:
            name = found[1] or f"__c3d_enum_{i}"
            if found[2].rstrip().endswith("}"):
                declarations[i] = "enum"
                line = f"{name}: {ENUM} = {found[2].rstrip()[:-1].strip()!r}"
            else:
                open_enum, line = [i, name, ""], ""
        found = re.fullmatch(r"(\s*)match (.+):", line)
        if found:
            declarations[i] = "match"
            matchers.append([i, len(found[1]), None, 0, found[2]])
            line = found[1] + "if True:"
        lines.append(line)
    if open_enum or closes:
        raise SyntaxError("enum ou string sem fechamento", ("", len(lines), 1, raw))
    return without_self(ast.parse("\n".join(lines))).body, declarations


def referenced_nodes(objects):
    """Manter alvos de @onready em slots proprios, mesmo sem controlador."""
    paths = set()
    for obj in objects:
        if "script" not in obj:
            continue
        script = obj["script"]
        try:
            body, kinds = parse(script["source"])
        except SyntaxError as exc:
            raise ValueError(f"{script['file']}:{exc.lineno}: {exc.msg}") from exc
        for item in body:
            if kinds.get(item.lineno) == "@onready var":
                base = script.get("path", obj.get("path", ""))
                paths.add(posixpath.normpath(posixpath.join(base, item.value.value)))
    return paths


class Script:
    def __init__(self, scene, slot, objects, paths, events):
        self.objects = objects
        obj = objects[slot]
        self.slot, self.obj, self.scene = slot, obj, scene
        script = obj["script"]
        self.file = script["file"]
        self.line = 1
        self.constants = {"PI": literal(math.pi), "TAU": literal(math.tau),
                          "true": literal(True), "false": literal(False)}
        self.fields, self.refs, self.methods = {}, {}, {}
        self.enums, self.int_values, self.pending = {}, {}, []
        self.singleton = obj.get("singleton")
        self.definitions = []
        self.events = events
        self.acoustics, self.controls = {}, {}
        self.moves = False
        self.path = script.get("path", obj.get("path", ""))
        self.timers, self.templates, self.instances = {}, {}, {}
        self.offset = script.get("offset", [0, 0, 0])
        self.actor = "radius" in obj
        self.controller = "controller" in obj
        self.visuals = set()
        self.hulls = {}
        base = obj.get("controller", "CharacterBody3D" if self.actor else "MeshInstance3D")
        try:
            items, self.declarations = parse(script["source"])
            self.names = self.constants
            self.method = None
            declarations, seen = [], set()
            # Os enums entram primeiro para servir de tipo em qualquer ordem do script.
            for item in items:
                if (isinstance(item, ast.AnnAssign) and self.declarations.get(item.lineno) == "enum"
                        and not item.target.id.startswith("__c3d_enum_")):
                    self.line = item.lineno
                    name = item.target.id
                    if name in self.enums or name in self.constants or self.reserved(name):
                        raise ValueError("nome repetido: " + name)
                    self.enums[name] = {}
                    seen.add(name)
            for item in items:
                self.line = item.lineno
                if isinstance(item, ast.Expr) and (isinstance(item.value, ast.Constant)
                                                  or isinstance(item.value, ast.Name)
                                                  and item.value.id in ("extends_" + base, "extends_Node3D")):
                    continue
                if isinstance(item, ast.If) and self.declarations.get(item.lineno) == "match":
                    raise ValueError("use match dentro de funcoes")
                if isinstance(item, ast.FunctionDef):
                    if self.declarations.get(item.lineno) == "signal":
                        params = [annotation(a.annotation, "float", self.enums) for a in item.args.args]
                        if item.args.defaults or item.args.vararg or item.args.kwarg or item.args.kwonlyargs:
                            raise ValueError("use parametros simples no sinal")
                        events.signals[self.path, item.name] = Signal(params)
                    else:
                        self.declare_method(item)
                    continue
                if not isinstance(item, ast.AnnAssign) or item.lineno not in self.declarations:
                    raise ValueError("esperado extends, var, const ou func")
                name = item.target.id
                if (self.declarations[item.lineno] != "enum" and name in seen
                        or name in self.constants or self.reserved(name)):
                    raise ValueError("nome repetido: " + name)
                seen.add(name)
                declarations.append(item)
            for item in self.ordered(declarations):
                self.line = item.lineno
                self.declare(item, paths, events)
            if self.singleton is not None:
                if self.refs or any(k in CALLBACKS for k in self.methods):
                    raise ValueError("use Autoload de dados com metodos comuns, sem callbacks")
            elif not self.methods or self.actor and "_physics_process" not in self.methods:
                raise ValueError("falta funcao ou _physics_process do personagem")
        except (SyntaxError, ValueError) as exc:
            raise ValueError(f"{self.file}:{getattr(exc, 'lineno', self.line)}: {exc}") from exc

    def ordered(self, declarations):
        """Consts e enums primeiro, na ordem das dependencias; os campos seguem o fonte."""
        kinds = self.declarations
        pending = [d for d in declarations if kinds[d.lineno] in ("const", "enum")]
        ready = []
        while pending:
            names = {d.target.id for d in pending if not d.target.id.startswith("__c3d_enum_")} | {
                m for d in pending if d.target.id.startswith("__c3d_enum_") for m in self.members(d.value.value)}
            progress = [d for d in pending if not self.dependencies(d) & names]
            if not progress:
                self.line = pending[0].lineno
                raise ValueError("referencia circular entre constantes: " + pending[0].target.id)
            ready += progress
            pending = [d for d in pending if d not in progress]
        return ready + [d for d in declarations if kinds[d.lineno] not in ("const", "enum")]

    def dependencies(self, item):
        nodes = [item.value] if self.declarations[item.lineno] == "const" else [
            ast.parse(e.partition("=")[2].strip(), mode="eval").body
            for e in item.value.value.split(",") if "=" in e]
        found = set()
        for node in nodes:
            for part in ast.walk(node):
                if isinstance(part, ast.Name):
                    found.add(part.id)
                elif isinstance(part, ast.Attribute) and isinstance(part.value, ast.Name):
                    found.add(part.value.id)
        return found

    @staticmethod
    def members(text):
        return [m.partition("=")[0].strip() for m in text.split(",") if m.strip()]

    def declare(self, item, paths, events):
        slot, script, obj = self.slot, self.obj["script"], self.obj
        name, kind = item.target.id, self.declarations[item.lineno]
        if kind == "enum":
            self.declare_enum(None if name.startswith("__c3d_enum_") else name, item.value.value)
            return
        if name in self.fields or name in self.constants or name in self.enums or self.reserved(name):
            raise ValueError("nome repetido: " + name)
        if (kind != "@onready var" and isinstance(item.annotation, ast.Name)
                and item.annotation.id in ("PackedScene", "MeshInstance3D")):
            if self.controller:
                raise ValueError("instancias requerem um controlador com malha")
            if not isinstance(item.value, ast.Constant) or item.value.value is not None:
                raise ValueError("declare a instancia sem valor inicial")
            if item.annotation.id == "PackedScene" and kind == "@export var" and name in script.get("templates", {}):
                self.templates[name] = script["templates"][name]
            elif item.annotation.id == "MeshInstance3D" and kind == "var":
                self.instances[name] = (f"child{slot}v{len(self.instances)}", None)
            else:
                raise ValueError("use @export var com PackedScene e var com MeshInstance3D")
            return
        if kind == "@onready var":
            rel = item.value.value
            path = posixpath.normpath(posixpath.join(self.path, rel))
            if rel.startswith("/"):
                raise ValueError("use caminho relativo")
            if self.actor and rel == obj.get("visual"):
                self.visuals.add(name)
                return
            if path not in paths and posixpath.dirname(path) in paths:
                parent = paths[posixpath.dirname(path)]
                body = self.objects[parent]
                if body.get("buoyancy") and body.get("visual") == posixpath.basename(path):
                    self.hulls[name] = parent
                    return
            if path in events.audio:
                self.acoustics[name] = events.audio[path]
                return
            if path in events.hud:
                self.controls[name] = events.hud[path]
                return
            if path in events.timer_names:
                self.timers[name] = events.timer_names[path]
                return
            if rel.startswith("/") or path not in paths:
                raise ValueError("no ausente da cena exportada: " + rel)
            self.refs[name] = paths[path]
            return
        init = self.expr(item.value)
        hint = annotation(item.annotation, "auto", self.enums)
        typ = init.kind if hint == "auto" else hint
        code = init.as_type(typ)
        if kind == "const":
            key = f"n{slot}c{len(self.definitions)}"
            self.definitions.append(f"[[maybe_unused]] const {TYPES[typ]} {key} = {code};")
            self.constants[name] = Value(key, typ)
            value = self.int_value(item.value)
            if typ == "int" and value is not None:
                self.int_values[name] = value
        else:
            if kind == "@export var":
                if name not in script["params"]:
                    raise ValueError("parametro ausente no Inspector: " + name)
                value = script["params"][name]
                if typ == "int" and type(value) is float and value.is_integer():
                    value = int(value)
                code = literal(value).as_type(typ)
            self.fields[name] = (f"n{slot}v{len(self.fields)}", typ, code)

    def declare_enum(self, name, text):
        """Membros de um enum nomeado ficam em Nome.MEMBRO; os de um enum anonimo viram constantes."""
        scope, values, value = {}, {}, -1
        for entry in text.split(","):
            member, sep, expression = entry.strip().partition("=")
            member = member.strip()
            if not member:
                continue
            if not re.fullmatch(r"\w+", member) or member in values:
                raise ValueError("membro de enum invalido: " + member)
            if sep:
                value = self.int_value(ast.parse(expression.strip(), mode="eval").body, scope)
                if value is None:
                    raise ValueError("use inteiros constantes no enum: " + member)
            else:
                value += 1
            values[member] = scope[member] = value
        if name is not None:
            if name in self.constants or name in self.fields or self.reserved(name):
                raise ValueError("nome repetido: " + name)
            self.enums.setdefault(name, {})
        for member, number in values.items():
            if name is None and (member in self.constants or member in self.fields or self.reserved(member)):
                raise ValueError("nome repetido: " + member)
            key = f"n{self.slot}c{len(self.definitions)}"
            self.definitions.append(f"[[maybe_unused]] const int64_t {key} = int64_t({number});")
            self.int_values[f"{name}.{member}" if name else member] = number
            (self.enums[name] if name else self.constants)[member] = Value(key, "int")

    def int_value(self, node, scope=None):
        """Valor inteiro constante de uma expressao simples, ou None."""
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if isinstance(node, ast.Name):
            for table in (scope, self.int_values):
                if table and node.id in table:
                    return table[node.id]
            if node.id not in self.names and node.id not in self.fields:
                return GLOBAL_CONSTANTS.get(node.id)
            return None
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id in self.enums:
                return self.int_values.get(f"{node.value.id}.{node.attr}")
            return CLASS_ENUMS.get(node.value.id, {}).get(node.attr)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = self.int_value(node.operand, scope)
            return None if value is None else -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult)):
            a, b = self.int_value(node.left, scope), self.int_value(node.right, scope)
            if a is not None and b is not None:
                return a + b if isinstance(node.op, ast.Add) else a - b if isinstance(node.op, ast.Sub) else a * b
        return None

    def declare_method(self, fn):
        args = fn.args
        if (fn.decorator_list or args.defaults or args.vararg or args.kwarg or args.kwonlyargs
                or args.posonlyargs or fn.name in self.methods):
            raise ValueError("assinatura de funcao nao suportada")
        params = ["Node3D" if isinstance(a.annotation, ast.Name) and a.annotation.id == "Node3D"
                  else annotation(a.annotation, "float", self.enums) for a in args.args]
        ret = annotation(fn.returns, "void", self.enums)
        if fn.name in CALLBACKS:
            if ret != "void" or params != ([] if fn.name == "_ready" else ["float"]):
                raise ValueError("assinatura de callback invalida")
        elif fn.name in ("_init", "_enter_tree", "_exit_tree", "_input", "_unhandled_input", "_notification"):
            raise ValueError("callback nao suportado: " + fn.name)
        symbol = f"n{self.slot}f{len(self.methods)}"
        self.methods[fn.name] = (symbol, params, ret, fn)

    def reserved(self, name):
        return any(name in collection for collection in
                   (self.refs, self.timers, self.templates, self.instances, self.controls, self.acoustics, self.visuals, self.hulls))

    def target(self, node):
        if isinstance(node, ast.Name) and node.id == "self":
            return self.slot
        if isinstance(node, ast.Name) and node.id in self.refs:
            return self.refs[node.id]
        if isinstance(node, ast.Name) and node.id in self.events.singletons:
            return self.events.singletons[node.id]
        raise ValueError("use uma referencia @onready")

    def render_slot(self, node):
        slot = self.target(node)
        if "controller" in self.objects[slot]:
            raise ValueError("propriedade requer uma malha ou personagem")
        return slot

    def visible_slot(self, node):
        if isinstance(node, ast.Name) and node.id == "visible":
            if self.controller:
                raise ValueError("visible requer uma malha ou personagem")
            return self.slot
        if isinstance(node, ast.Attribute) and node.attr == "visible":
            return self.render_slot(node.value)
        return None

    def member(self, node):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            owner = node.value.id
            if owner in self.events.singletons or owner in self.refs:
                other = self.scene.get(self.target(node.value))
                if other and node.attr in other.fields:
                    return other.field_ref(node.attr, self.ret == "void")

    def field_ref(self, name, writable):
        key, kind, _ = self.fields[name]
        prefix = "vars." if self.singleton is None else "s.scripts."
        return Value(prefix + key, kind, writable)

    def expr(self, node):
        if isinstance(node, ast.Constant):
            return literal(node.value)
        if isinstance(node, ast.Name) and node.id in self.names:
            return self.names[node.id]
        if isinstance(node, ast.Name) and node.id in GLOBAL_CONSTANTS:
            return Value(f"int64_t({GLOBAL_CONSTANTS[node.id]})", "int")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id.startswith(MATCH):
            return self.match_value(node)
        if isinstance(node, ast.Call) and not node.args and not node.keywords:
            if ast.unparse(node.func) == "AStar3D.new" and self.method is None:
                return Value("GDAStar{}", "AStar3D")
            if ast.unparse(node.func) == "PackedVector3Array":
                return Value("GDPath{}", "PackedVector3Array")
        if isinstance(node, ast.Subscript):
            path = self.expr(node.value).as_type("PackedVector3Array")
            return Value(f"({path}).at({self.expr(node.slice).as_type('int')})", "Vector3")
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            source = node.value.id
            if self.method is not None:
                member = self.member(node)
                if member:
                    return member
            if source in VECTORS and node.attr in DIRECTIONS:
                values = DIRECTIONS[node.attr].copy()
                if source == "Vector2":
                    if values[2]:
                        raise ValueError("direcao invalida em Vector2")
                    values[1] *= -1 if node.attr in ("UP", "DOWN") else 1
                    values.pop()
                return literal(values)
            if source in self.names and self.names[source].kind in VECTORS:
                v = self.names[source]
                if node.attr in tuple("xyz"[:VECTORS[v.kind]]):
                    return Value(f"({v.code}).{node.attr}", "float")
            if source in self.enums:
                if node.attr not in self.enums[source]:
                    raise ValueError(f"membro ausente no enum {source}: {node.attr}")
                return self.enums[source][node.attr]
            if source in CLASS_ENUMS and node.attr in CLASS_ENUMS[source]:
                return Value(f"int64_t({CLASS_ENUMS[source][node.attr]})", "int")
            if source in self.controls and node.attr == "visible":
                return Value(f"vars.show{self.controls[source][0]}", "bool")
            if source in self.controls and node.attr == "position":
                index, control = self.controls[source]
                if control["kind"] == "ColorRect":
                    control["moving"] = True
                    return Value(f"vars.hudPos{index}", "Vector2")
            if source in self.timers and node.attr == "time_left":
                return Value(f"max(0.0f, {self.timers[source]}.left)", "float")
            if source in self.instances and node.attr == "position":
                return Value(f"vars.{self.instances[source][0]}", "Vector3")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in VECTORS and not node.keywords:
            return vector(node.func.id, [self.expr(arg).as_type("float") for arg in node.args])
        if isinstance(node, ast.IfExp):
            cond = self.expr(node.test).as_type("bool")
            a, b = self.expr(node.body), self.expr(node.orelse)
            kind = "float" if {a.kind, b.kind} == {"int", "float"} else a.kind
            if kind == "void":
                raise ValueError("expressao condicional requer valores")
            return Value(f"({cond} ? {a.as_type(kind)} : {b.as_type(kind)})", kind)
        if isinstance(node, ast.UnaryOp):
            v = self.expr(node.operand)
            if isinstance(node.op, ast.Not):
                return Value(f"(!{v.as_type('bool')})", "bool")
            if isinstance(node.op, (ast.UAdd, ast.USub)):
                if v.kind in VECTORS:
                    return v if isinstance(node.op, ast.UAdd) else arithmetic(v, ast.Mult(), literal(-1))
                return arithmetic(literal(0), ast.Sub() if isinstance(node.op, ast.USub) else ast.Add(), v)
        if isinstance(node, ast.BinOp):
            return arithmetic(self.expr(node.left), node.op, self.expr(node.right))
        if isinstance(node, ast.BoolOp):
            op = " && " if isinstance(node.op, ast.And) else " || "
            return Value("(" + op.join(self.expr(v).as_type("bool") for v in node.values) + ")", "bool")
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], (ast.In, ast.NotIn)):
            return self.contains(node)
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE:
            return self.compare(self.expr(node.left), node.ops[0], self.expr(node.comparators[0]))
        if self.method is not None:
            if isinstance(node, ast.Name) and node.id in self.refs:
                return Value(str(self.refs[node.id]), "Node3D")
            if isinstance(node, ast.Attribute) and node.attr == "global_position":
                idx = self.render_slot(node.value)
                return Value(f"gdPosition(s.object[{idx}].pos)", "Vector3")
            if isinstance(node, ast.Name) and node.id == "global_position" and not self.controller:
                return Value("gdPosition(o.pos)", "Vector3")
            if isinstance(node, ast.Attribute) and node.attr in POSITION and isinstance(node.value, ast.Attribute):
                v = self.expr(node.value)
                if v.kind == "Vector3":
                    return Value(f"({v.code}).{node.attr}", "float")
            if isinstance(node, ast.Name) and node.id == "position" and not self.controller:
                return vector("Vector3", [f"({sign}o.pos.{axis} + {number(self.offset[i])})"
                                          for axis, sign, i in POSITION.values()])
            slot = self.visible_slot(node)
            if slot is not None:
                return Value(f"s.slotVisible({slot})", "bool")
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id == "position" and not self.controller and node.attr in POSITION):
                axis, sign, index = POSITION[node.attr]
                return Value(f"({sign}o.pos.{axis} + {number(self.offset[index])})", "float")
            if isinstance(node, ast.Call) and not node.keywords:
                return self.call(node)
        raise ValueError("expressao nao suportada: " + ast.unparse(node))

    def match_value(self, node):
        """O sujeito do match vira uma variavel local, avaliada uma unica vez."""
        key = node.func.id
        if key in self.names or len(node.args) != 1:
            raise ValueError("expressao invalida no match")
        line, self.line = self.line, int(key[len(MATCH):])
        value = self.expr(node.args[0])
        self.line = line
        self.names[key] = Value(f"v{line}", value.kind)
        self.pending.append(f"{TYPES[value.kind]} v{line} = {value.code};")
        return self.names[key]

    def compare(self, a, op, b):
        op = COMPARE[type(op)]
        if a.kind in VECTORS or b.kind in VECTORS:
            if a.kind != b.kind or op not in ("==", "!="):
                raise ValueError("compare vetores da mesma dimensao")
        elif "void" in (a.kind, b.kind) or (
                {a.kind, b.kind} & {"bool", "Node3D"} and not (a.kind == b.kind and op in ("==", "!="))):
            raise ValueError("comparacao invalida")
        return Value(f"({a.code} {op} {b.code})", "bool")

    def contains(self, node):
        """x in [a, b] compara cada elemento, como o Array.has do Godot (mesmo tipo Variant)."""
        items = node.comparators[0].elts if isinstance(node.comparators[0], (ast.List, ast.Tuple)) else None
        if not items:
            raise ValueError("use in com uma lista literal de valores")
        left = self.expr(node.left)
        same = isinstance(node.ops[0], ast.In)
        tests = []
        for item in items:
            right = self.expr(item)
            if right.kind != left.kind:
                raise ValueError("in compara valores do mesmo tipo")
            tests.append(f"({left.code} {'==' if same else '!='} {right.code})")
        return Value("(" + (" || " if same else " && ").join(tests) + ")", "bool")

    def call(self, node):
        target, name = self, ast.unparse(node.func)
        if not node.keywords and name not in self.methods:
            if name in FUNCTIONS:
                return self.builtin(name, node)
            if name in GENERIC or name in ("int", "float"):
                return self.generic(name, node)
        if name in ("Input.get_axis", "Input.get_vector", "Input.get_action_strength", "Input.is_action_pressed",
                    "Input.is_action_just_pressed"):
            if not all(isinstance(a, ast.Constant) and type(a.value) is str for a in node.args):
                raise ValueError("use nomes de acoes literais")
            self.events.input_used = True
            keys = tuple(self.events.actions.get(a.value, a.value[3:] if a.value.startswith("ui_") else None)
                         for a in node.args)
            if name == "Input.is_action_just_pressed" and keys == ("accept",):
                self.events.tap = True
                return Value("actionTap", "bool")
            if name == "Input.get_vector" and keys == ("left", "right", "up", "down"):
                return vector("Vector2", ["axisX", "axisZ"])
            if name == "Input.get_axis" and keys in AXES:
                return Value(AXES[keys], "float")
            if len(keys) == 1 and keys[0] in DIRECTIONS_INPUT:
                value = DIRECTIONS_INPUT[keys[0]]
                if name == "Input.get_action_strength":
                    return Value(f"max(0.0f, {value})", "float")
                if name == "Input.is_action_pressed":
                    return Value(f"({value} > 0.0f)", "bool")
            raise ValueError("associe as acoes de movimento a WASD ou setas no Input Map")
        if name in ("sin", "cos") and len(node.args) == 1:
            func = "sine" if name == "sin" else "cosine"
            return Value(f"{func}(toInt({self.expr(node.args[0]).as_type('float')} * 10430.37835f))", "float")
        if name in ("mini", "maxi", "clampi"):
            count = 3 if name == "clampi" else 2
            if len(node.args) != count:
                raise ValueError(f"{name} requer {count} argumentos")
            args = [self.expr(arg).as_type("int") for arg in node.args]
            return Value(f"{name[:-1]}({', '.join(args)})", "int")
        if name in ("atan2", "absf", "clampf", "minf", "maxf", "lerpf"):
            func, count = {"atan2": ("gdAtan2", 2), "absf": ("size", 1), "clampf": ("clamp", 3), "minf": ("min", 2),
                           "maxf": ("max", 2), "lerpf": ("gdLerp", 3)}[name]
            if len(node.args) != count:
                raise ValueError(f"{name} requer {count} argumentos")
            args = [self.expr(arg).as_type("float") for arg in node.args]
            return Value(f"{func}({', '.join(args)})", "float")
        if name == "is_instance_valid" and len(node.args) == 1 and isinstance(node.args[0], ast.Name):
            key = node.args[0].id
            if key in self.instances:
                return Value("vars." + self.instances[key][0] + "Live", "bool")
        if isinstance(node.func, ast.Attribute):
            method = node.func.attr
            owner = node.func.value
            if isinstance(owner, ast.Name) and owner.id in self.names:
                ref = self.names[owner.id]
                if ref.kind == "PackedVector3Array" and method in ("size", "is_empty") and not node.args:
                    return Value(f"{ref.code}.{method}()", "int" if method == "size" else "bool")
                if ref.kind == "AStar3D":
                    signatures = {
                        "add_point": (["int", "Vector3"], "void"),
                        "connect_points": (["int", "int"] + (["bool"] if len(node.args) == 3 else []), "void"),
                        "get_closest_point": (["Vector3"], "int"),
                        "has_point": (["int"], "bool"),
                        "get_point_path": (["int", "int"], "PackedVector3Array"),
                    }
                    params, ret = signatures.get(method, ([], None))
                    if not ret or len(params) != len(node.args) or (ret == "void" and not ref.writable):
                        raise ValueError("assinatura AStar3D nao suportada")
                    args = []
                    for arg, typ in zip(node.args, params):
                        if typ == "int" and isinstance(arg, ast.Constant) and type(arg.value) is int and not 0 <= arg.value < 32:
                            raise ValueError("use IDs de AStar3D entre 0 e 31")
                        args.append(self.expr(arg).as_type(typ))
                    return Value(f"{ref.code}.{method}({', '.join(args)})", ret)
            if isinstance(owner, ast.Name) and owner.id in self.timers:
                timer = self.timers[owner.id]
                if method == "is_stopped" and not node.args:
                    return Value(f"(!{timer}.running)", "bool")
                if method == "start" and len(node.args) <= 1:
                    arg = self.expr(node.args[0]).as_type("float") if node.args else ""
                    return Value(f"{timer}.start({arg})", "void")
                if method == "stop" and not node.args:
                    return Value(f"{timer}.stop()", "void")
                raise ValueError("metodo de Timer invalido")
            if method in ("length", "length_squared", "normalized") and not node.args:
                v = self.expr(owner)
                if v.kind in VECTORS:
                    return Value(f"({v.code}).{method}()", v.kind if method == "normalized" else "float")
            if method in ("distance_to", "distance_squared_to", "direction_to", "dot", "lerp", "move_toward"):
                v = self.expr(owner)
                count = 2 if method in ("lerp", "move_toward") else 1
                if v.kind not in VECTORS or len(node.args) != count:
                    raise ValueError("metodo de vetor invalido")
                args = [self.expr(node.args[0]).as_type(v.kind)]
                if count == 2:
                    args.append(self.expr(node.args[1]).as_type("float"))
                ret = v.kind if count == 2 or method == "direction_to" else "float"
                return Value(f"({v.code}).{method}({', '.join(args)})", ret)
            target = self.scene.get(self.target(node.func.value))
            name = node.func.attr
        if not target or name not in target.methods or name in CALLBACKS:
            raise ValueError("funcao desconhecida ou reservada: " + name)
        symbol, params, ret, _ = target.methods[name]
        if len(node.args) != len(params):
            raise ValueError(f"{name} requer {len(params)} argumentos")
        self.dependencies.add(symbol)
        args = [self.expr(arg).as_type(typ) for arg, typ in zip(node.args, params)]
        return Value(f"{symbol}({', '.join(args)})", ret)

    def builtin(self, name, node):
        template, params, ret = FUNCTIONS[name]
        if len(node.args) != len(params):
            raise ValueError(f"{name} requer {len(params)} argumentos")
        if template.count("{0}") > 1 and any(isinstance(n, ast.Call) for a in node.args for n in ast.walk(a)):
            raise ValueError(f"use variaveis nos argumentos de {name}")
        args = [self.expr(arg).as_type(typ) for arg, typ in zip(node.args, params)]
        return Value(template.format(*args), ret)

    def generic(self, name, node):
        """int(), float() e as formas genericas de abs, sign, clamp, min, max e lerp."""
        if not node.args:
            raise ValueError(f"{name} requer argumentos")
        first = self.expr(node.args[0])
        if name in ("int", "float"):
            if len(node.args) != 1:
                raise ValueError(f"{name} requer 1 argumento")
            if first.kind == name:
                return first
            if first.kind == "bool":
                return Value(f"int64_t({first.code})" if name == "int" else f"float({first.code})", name)
            if first.kind == "float" and name == "int":
                return Value(f"int64_t(toInt({first.code}))", "int")
            if first.kind == "int":
                return Value(f"float({first.code})", "float")
            raise ValueError(f"{name} requer um numero")
        if name == "lerp" and first.kind in VECTORS:
            if len(node.args) != 3:
                raise ValueError("lerp requer 3 argumentos")
            other, weight = self.expr(node.args[1]).as_type(first.kind), self.expr(node.args[2]).as_type("float")
            return Value(f"({first.code}).lerp({other}, {weight})", first.kind)
        if first.kind not in ("int", "float"):
            raise ValueError(f"{name} requer numeros")
        if name in ("min", "max") and any(self.expr(arg).kind != first.kind for arg in node.args[1:]):
            raise ValueError(f"use {name} com argumentos do mesmo tipo")
        chosen = GENERIC[name][first.kind == "float"]
        return self.call(ast.Call(func=ast.Name(id=chosen, ctx=ast.Load()), args=node.args, keywords=node.keywords))

    def move(self):
        radius = self.obj["radius"]
        contacts = []
        for slot, other in enumerate(self.objects):
            if "radius" not in other or slot == self.slot:
                continue
            if not self.obj.get("mask", 1) & other.get("layer", 1):
                continue
            r = other["radius"]
            distance = radius + r
            # O personagem nao muda de altura. Projetar o contato entre capsulas uma vez.
            gap = abs(self.obj["at"][2] - other["at"][2])
            gap = max(0, gap + distance - (self.obj["height"] + other["height"]) / 2)
            if gap < distance:
                reach = number(math.sqrt(distance**2 - gap**2))
                contacts.append(f"separate(pos, s.object[{slot}].pos, {reach});")
        velocity = self.names["velocity"].code
        return (f"moveActor(scratch, o, {number(radius)}, -{velocity}.z*dt, -{velocity}.x*dt, "
                "[&]([[maybe_unused]] Vec& pos) { " + " ".join(contacts) + " });")

    def statement(self, stmt, nested):
        if isinstance(stmt, ast.AnnAssign) and self.declarations.get(stmt.lineno) == "var":
            name = stmt.target.id
            if name in self.names or self.reserved(name):
                raise ValueError("nome local repetido: " + name)
            init = self.expr(stmt.value)
            if init.kind == "AStar3D":
                raise ValueError("mantenha o grafo como campo do script")
            typ = annotation(stmt.annotation, "auto", self.enums)
            code = init.as_type(typ)
            typ = init.kind if typ == "auto" else typ
            dest = f"v{stmt.lineno}"
            self.names[name] = Value(dest, typ, True)
            return f"{TYPES[typ]} {dest} = {code};"
        if isinstance(stmt, ast.Return):
            if self.ret == "void" and stmt.value is None:
                if self.actor and self.method == "_physics_process" and not self.moved:
                    raise ValueError("retorno antes de move_and_slide")
                return "return;"
            if self.ret == "void" or stmt.value is None:
                raise ValueError("confira o tipo de retorno")
            return "return " + self.expr(stmt.value).as_type(self.ret) + ";"
        if isinstance(stmt, (ast.Assign, ast.AugAssign)):
            if isinstance(stmt, ast.Assign) and len(stmt.targets) != 1:
                raise ValueError("use uma atribuicao por linha")
            op = stmt.op if isinstance(stmt, ast.AugAssign) else None
            dest = stmt.target if op else stmt.targets[0]
            # Copiar a transformacao global da malha flutuante para um
            # acessorio rigido. Ambos recebem a mesma pose apos a simulacao.
            if (isinstance(dest, ast.Name) and dest.id == "global_transform" and not op
                    and self.method in ("_ready", "_process") and not self.actor and not self.controller
                    and isinstance(stmt.value, ast.Attribute) and stmt.value.attr == "global_transform"
                    and isinstance(stmt.value.value, ast.Name) and stmt.value.value.id in self.hulls):
                slot = self.hulls[stmt.value.value.id]
                self.moves = True
                return (f"o.pos = s.object[{slot}].pos; o.yaw = s.object[{slot}].yaw; "
                        f"s.ocean.support[{self.slot}] = {slot+1};")
            if isinstance(dest, ast.Name) and dest.id in self.instances and self.ret == "void" and not op:
                call = stmt.value
                if (not isinstance(call, ast.Call) or call.args or call.keywords or not isinstance(call.func, ast.Attribute)
                        or call.func.attr != "instantiate" or not isinstance(call.func.value, ast.Name)
                        or call.func.value.id not in self.templates):
                    raise ValueError("use uma PackedScene exportada com instantiate()")
                key, previous = self.instances[dest.id]
                template = call.func.value.id
                if previous is not None and previous != template:
                    raise ValueError("use um unico modelo por referencia de instancia")
                self.instances[dest.id] = (key, template)
                x, y, z = self.templates[template]["at"]
                pos = literal([-y, z, -x]).code
                return f"vars.{key} = {pos}; vars.{key}Live = true; vars.{key}Added = false;"
            if (isinstance(dest, ast.Attribute) and isinstance(dest.value, ast.Name)
                    and dest.value.id in self.controls and self.ret == "void" and not op):
                index, control = self.controls[dest.value.id]
                refresh = "s.scripts.refresh = 3"
                # Um controle folha so altera sua propria area. Um Control
                # pode esconder filhos fora da sua caixa e exige atualizacao ampla.
                leaf = control["kind"] != "Control" and not any(
                    c.get("path", "").startswith(control.get("path", "") + "/")
                    for _, c in self.controls.values())
                if (dest.attr == "text" or (dest.attr == "visible" and leaf)) and "rect" in control:
                    rect = ", ".join(str(int(c)) for c in control["rect"])
                    refresh = f"GDOverlay<State>::invalidate(s, {rect})"
                if dest.attr == "visible":
                    control["toggle"] = True
                    field, value = f"show{index}", self.expr(stmt.value).as_type("bool")
                elif dest.attr == "position" and control["kind"] == "ColorRect":
                    control["moving"] = True
                    value = self.expr(stmt.value).as_type("Vector2")
                    return f"vars.hudPos{index} = {value};"
                elif (dest.attr == "text" and control["kind"] == "Label" and isinstance(stmt.value, ast.Call)
                      and ast.unparse(stmt.value.func) == "str" and len(stmt.value.args) == 1 and not stmt.value.keywords):
                    control["numeric"] = True
                    value = self.expr(stmt.value.args[0]).as_type("int")
                    return (f"if (vars.text{index} != -1 || vars.count{index} != {value}) {{ "
                            f"vars.text{index} = -1; vars.count{index} = {value}; {refresh}; }}")
                elif (dest.attr == "text" and control["kind"] == "Label"
                      and isinstance(stmt.value, ast.Constant) and type(stmt.value.value) is str):
                    texts = control.setdefault("options", [control["text"]])
                    if stmt.value.value not in texts:
                        texts.append(stmt.value.value)
                    field, value = f"text{index}", texts.index(stmt.value.value)
                else:
                    raise ValueError("use visible, position de ColorRect ou texto literal de Label")
                return f"if (vars.{field} != {value}) {{ vars.{field} = {value}; {refresh}; }}"
            val = self.expr(stmt.value)
            ref = self.names.get(dest.id) if isinstance(dest, ast.Name) else self.member(dest)
            if ref:
                if not ref.writable or ref.kind == "AStar3D":
                    raise ValueError("destino somente leitura")
                if op:
                    val = arithmetic(ref, op, val)
                return f"{ref.code} = {val.as_type(ref.kind)};"
            if isinstance(dest, ast.Attribute) and isinstance(dest.value, ast.Name) and dest.value.id in self.names:
                v = self.names[dest.value.id]
                if v.writable and v.kind in VECTORS and dest.attr in tuple("xyz"[:VECTORS[v.kind]]):
                    if dest.value.id == "velocity" and dest.attr == "y":
                        raise ValueError("movimento vertical nao suportado")
                    if op:
                        val = arithmetic(self.expr(dest), op, val)
                    return f"{v.code}.{dest.attr} = {val.as_type('float')};"
            if self.ret != "void":
                raise ValueError("funcoes com retorno nao alteram a cena")
            if (isinstance(dest, ast.Attribute) and isinstance(dest.value, ast.Name)
                    and dest.attr == "position" and dest.value.id in self.instances):
                ref = self.expr(dest)
                if op:
                    val = arithmetic(ref, op, val)
                return f"{ref.code} = {val.as_type('Vector3')};"
            slot = self.visible_slot(dest)
            if slot is not None and not op:
                return f"setVisible({slot}, {val.as_type('bool')});"
            path = ast.unparse(dest)
            if not op and ((path == "rotation.y" and not self.actor and not self.controller and not self.instances)
                           or any(path == visual + ".rotation.y" for visual in self.visuals)):
                return f"o.yaw = int16_t(toInt({val.as_type('float')} * 10430.37835f));"
            if self.controller:
                raise ValueError("controlador sem malha nao pode se mover")
            if path == "position" or path.startswith("position."):
                self.moves = True
            if path == "position" and (not self.actor or not op) and (not op or isinstance(op, (ast.Add, ast.Sub))):
                code = val.as_type("Vector3")
                if op:
                    return f"o.pos = o.pos {MATH[type(op)]} ({code}).world();"
                return f"o.pos = ({code} - {literal(self.offset).code}).world();"
            if path in ("position.x", "position.y", "position.z") and not self.actor and isinstance(op, (ast.Add, ast.Sub)):
                axis, sign, _ = POSITION[path[-1]]
                token = "-" if bool(sign) == isinstance(op, ast.Add) else "+"
                return f"o.pos.{axis} {token}= {val.as_type('float')};"
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and self.ret == "void":
            call = stmt.value
            name = ast.unparse(call.func)
            if name == "get_tree().change_scene_to_file" and len(call.args) == 1 and not call.keywords:
                scene = call.args[0]
                if not isinstance(scene, ast.Constant) or scene.value not in self.events.destinations:
                    raise ValueError('use change_scene_to_file("res://cena.tscn") com destino exportado')
                return f"s.scripts.next = {self.events.destinations[scene.value]+1};"
            if name == "add_child" and not call.keywords and len(call.args) == 1 and isinstance(call.args[0], ast.Name):
                child = call.args[0].id
                if child in self.instances:
                    return f"vars.{self.instances[child][0]}Added = true;"
            if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and not call.keywords:
                source = call.func.value.id
                if call.func.attr == "play" and source in self.acoustics and not call.args:
                    return f"sound = {self.acoustics[source]+1};"
                if call.func.attr == "queue_free" and source in self.instances and not call.args:
                    return f"vars.{self.instances[source][0]}Live = false;"
                if call.func.attr == "emit":
                    signal = self.events.signals.get((self.path, source))
                    if not signal or len(call.args) != len(signal.params):
                        raise ValueError("sinal ou argumentos invalidos: " + source)
                    self.dependencies.update(signal.listeners)
                    args = [f"arg{i}" for i in range(len(call.args))]
                    copy = [f"const {TYPES[t]} {key} = {self.expr(v).as_type(t)};"
                            for t, key, v in zip(signal.params, args, call.args)]
                    return " ".join(["{", *copy, signal.dispatch(*args), "}"])
            if not call.args and not call.keywords and isinstance(call.func, ast.Attribute) and call.func.attr in ("hide", "show"):
                owner = call.func.value
                show = "true" if call.func.attr == "show" else "false"
                if isinstance(owner, ast.Name) and owner.id in self.controls:
                    index, control = self.controls[owner.id]
                    control["toggle"] = True
                    return f"if (vars.show{index} != {show}) {{ vars.show{index} = {show}; s.scripts.refresh = 3; }}"
                return f"setVisible({self.render_slot(owner)}, {show});"
            if name == "rotate_y" and not self.controller and not self.actor and len(call.args) == 1 and not call.keywords:
                if self.instances:
                    raise ValueError("pai de instancia nao pode girar")
                self.moves = True
                rad = self.expr(call.args[0]).as_type("float")
                return f"o.yaw = int16_t(o.yaw + int16_t(toInt({rad} * 10430.37835f)));"
            if name == "move_and_slide" and not call.args and not call.keywords:
                if not self.actor or self.method != "_physics_process" or nested or self.moved:
                    raise ValueError("use move_and_slide() uma vez no _physics_process do personagem")
                self.moved = True
                return self.move()
            return self.expr(call).as_type("void") + ";"
        raise ValueError("instrucao nao suportada")

    def loop(self, stmt):
        if not isinstance(stmt.target, ast.Name) or stmt.orelse:
            raise ValueError("use for com um indice simples")
        name = stmt.target.id
        if name in self.names or self.reserved(name):
            raise ValueError("nome local repetido: " + name)
        source = stmt.iter
        if isinstance(source, ast.Call) and ast.unparse(source.func) == "range" and not source.keywords:
            args = source.args
        else:
            args = [source]
        values = [self.int_value(arg) for arg in args]
        if None in values:
            raise ValueError("use inteiros constantes no laco")
        if not 1 <= len(values) <= 3 or any(abs(x) > 1000000 for x in values):
            raise ValueError("use range com um a tres inteiros constantes")
        seq = range(*values)
        if len(seq) > 1024:
            raise ValueError("limite de 1024 iteracoes por laco")
        index = f"i{stmt.lineno}"
        self.names[name] = Value(index, "int")
        body, _ = self.block(stmt.body, True, True)
        del self.names[name]
        test = "<" if seq.step > 0 else ">"
        return [f"for (int64_t {index} = {seq.start}; {index} {test} {seq.stop}; {index} += {seq.step}) {{",
                *body, "}"]

    def wrapped(self, stmt):
        return (isinstance(stmt, ast.If) and self.declarations.get(stmt.lineno) == "match"
                and isinstance(stmt.test, ast.Constant) and stmt.test.value is True and not stmt.orelse)

    def block(self, statements, nested=False, in_loop=False):
        saved = self.names
        self.names = saved.copy()
        code, returns = [], False
        for stmt in statements:
            self.line = stmt.lineno
            if returns:
                raise ValueError("codigo depois de return")
            if self.wrapped(stmt):
                # Um match nao abre escopo: o sujeito e declarado no bloco que o contem.
                lines, returns = self.block(stmt.body, nested, in_loop)
                code.extend(lines)
            elif isinstance(stmt, ast.If):
                test = self.expr(stmt.test).as_type("bool")
                code.extend(self.pending)
                self.pending = []
                code.append("if (" + test + ") {")
                yes, a = self.block(stmt.body, True, in_loop)
                code.extend(yes)
                if stmt.orelse:
                    code.append("} else {")
                    no, b = self.block(stmt.orelse, True, in_loop)
                    code.extend(no)
                    returns = a and b
                code.append("}")
            elif isinstance(stmt, ast.For) and not in_loop:
                code.extend(self.loop(stmt))
            elif in_loop and isinstance(stmt, (ast.Break, ast.Continue)):
                code.append("break;" if isinstance(stmt, ast.Break) else "continue;")
            elif isinstance(stmt, ast.Pass):
                continue
            elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                continue
            else:
                start = len(code)
                code.append(self.statement(stmt, nested))
                code[start:start] = self.pending
                self.pending = []
                returns = isinstance(stmt, ast.Return)
        self.names = saved
        return code, returns

    def emit(self, name):
        symbol, params, self.ret, fn = self.methods[name]
        self.method, self.line = name, fn.lineno
        self.moved, self.dependencies, self.pending = False, set(), []
        self.names = dict(self.constants)
        if self.actor:
            self.names["velocity"] = Value(f"vars.velocity{self.slot}", "Vector3", self.ret == "void")
        for field in self.fields:
            self.names[field] = self.field_ref(field, self.ret == "void")
        args = []
        try:
            for i, (arg, typ) in enumerate(zip(fn.args.args, params)):
                if arg.arg in self.names or self.reserved(arg.arg):
                    raise ValueError("nome de parametro repetido: " + arg.arg)
                self.names[arg.arg] = Value(f"p{i}", typ, True)
                args.append(f"[[maybe_unused]] {TYPES[typ]} p{i}")
            lines, returns = self.block(fn.body)
            if self.ret != "void" and not returns:
                raise ValueError("falta return em um caminho da funcao")
            if self.actor and name == "_physics_process" and not self.moved:
                raise ValueError("falta move_and_slide()")
        except ValueError as exc:
            raise ValueError(f"{self.file}:{self.line}: {exc}") from exc
        start = f"[[maybe_unused]] auto {symbol} = [&]({', '.join(args)}) -> {TYPES[self.ret]} {{"
        obj = f"[[maybe_unused]] auto& o = s.object[{self.slot}];"
        return "\n".join([start, *([] if self.controller else [obj]), *lines, "};"])


@dataclass
class Behavior:
    fields: list
    steps: list
    input_used: bool
    regions: list = field(default_factory=list)
    shared: list = field(default_factory=list)
    tap: bool = False
    static_geometry: bool = False
    sway: int = 0
    atmosphere: dict = field(default_factory=dict)
    ocean: bool = False
    deadzone: float = 0.0
    buoyancy: dict = field(default_factory=dict)
    dense: bool = False
    biome: bool = False
    terrain: str = ""
    sky_gain: float = 1.0
    day_cycle: bool = False
    precipitation: bool = False
    grade: list = field(default_factory=list)
    draw: list = field(default_factory=list)
    fixed_steps: list = field(default_factory=list)
    dialogue: bool = False
    retain_rigid: bool = False
    puppets: list = field(default_factory=list)
    addon_init: list = field(default_factory=list)
    receivers: dict = field(default_factory=dict)
    handlers: dict = field(default_factory=dict)
    before_process: int = 0


def compile_behavior(objects, event_data, instances):
    events = Events(event_data or {})
    finish = []
    # O personagem e a malha centrada compartilham um slot. O controlador
    # pertence ao corpo, e nao ao filho que fornece os vertices.
    paths = {}
    # Os controladores sem geometria so participam da resolucao de scripts.
    nodes = objects + (event_data or {}).get("controllers", [])
    for idx, data in enumerate((event_data or {}).get("autoloads", [])):
        events.singletons[data["name"]] = len(nodes)
        nodes.append(dict(controller="Node", singleton=idx,
                          script=dict(data, params={}, path="/root/" + data["name"])))
    for i, obj in enumerate(nodes):
        path = obj.get("script", {}).get("path", obj.get("path"))
        if path:
            paths[path] = i
    scene = {}
    for i, obj in enumerate(nodes):
        if "script" in obj:
            scene[i] = Script(scene, i, nodes, paths, events)
            script = scene[i]
            if script.singleton is not None:
                for j, (name, (_, typ, code)) in enumerate(script.fields.items()):
                    script.fields[name] = (f"global{script.singleton}v{j}", typ, code)
    events.bind(scene, paths)
    fields, init, bodies, locations, constants = [], [], {}, {}, []
    shared, startup = [], []
    callbacks = {key: [] for key in CALLBACKS}
    graph = TopologicalSorter()
    for script in scene.values():
        constants.extend(script.definitions)
        if script.actor:
            fields.append(f"GDVector velocity{script.slot};")
            init.append(f"vars.velocity{script.slot} = {{}};")
        for key, typ, code in script.fields.values():
            if script.singleton is not None:
                shared.append(f"{TYPES[typ]} {key};")
                startup.append(f"s.scripts.{key} = {code};")
            else:
                fields.append(f"{TYPES[typ]} {key};")
                init.append(f"vars.{key} = {code};")
        for name, (symbol, _, _, fn) in script.methods.items():
            bodies[symbol] = script.emit(name)
            locations[symbol] = f"{script.file}:{fn.lineno}: {name}"
            graph.add(symbol, *sorted(script.dependencies))
            if name in callbacks:
                callbacks[name].append(symbol + ("();" if name == "_ready" else "(dt);"))
        if script.actor or script.moves:
            if any(path.startswith(script.path + "/") for path in events.areas):
                raise ValueError(script.file + ": Area3D requer um pai fixo")
        for key, template in script.instances.values():
            if not template:
                raise ValueError(script.file + ": falta instantiate() para a instancia")
            slot = len(objects) + len(instances)
            instances.append(script.templates[template])
            fields.append(f"GDVector {key}; bool {key}Live, {key}Added;")
            ref = "vars." + key
            init.append(f"{ref}Live = {ref}Added = false; {ref} = {{}};")
            finish.append(f"""setVisible({slot}, {ref}Live && {ref}Added);
if ({ref}Live) s.object[{slot}].pos = s.object[{script.slot}].pos + {ref}.world();""")
    steps = events.generate(objects, fields, init, number, literal)
    # Cada lambda so chama funcoes ja emitidas, mesmo entre scripts diferentes.
    try:
        ordered = [bodies[symbol] for symbol in graph.static_order()]
    except CycleError as exc:
        raise ValueError("recursao: " + " -> ".join(locations[k] for k in exc.args[1])) from exc
    for i, control in events.hud.values():
        fields.append(f"bool show{i};")
        init.append(f"vars.show{i} = {int(control['visible'])};")
        if control.get("moving"):
            fields.append(f"GDVector hudPos{i};")
            position = literal(control.get("position", control["rect"][:2]))
            init.append(f"vars.hudPos{i} = {position.as_type('Vector2')};")
        if control["kind"] == "Label":
            if control.get("numeric"):
                fields.append(f"int64_t count{i};")
                init.append(f"vars.count{i} = 0;")
            fields.append(f"int text{i};")
            init.append(f"vars.text{i} = 0;")
    for i, audio in enumerate((event_data or {}).get("audio", [])):
        if audio["auto"]:
            init.append(f"sound = {i+1};")
    if startup:
        init = ["if (boot) {", *startup, "}", *init]
    code = [*constants, *ordered, "if (!s.scripts.ready) {", *init, "s.scripts.ready = true;",
            *callbacks["_ready"], "}"]
    before_process = len(code)
    code.extend([*steps, *callbacks["_physics_process"], *callbacks["_process"], *finish])

    def uniform(prop, key, kind="float"):
        owner, _, name = prop.partition(".")
        source = scene.get(events.singletons.get(owner))
        if not source or name not in source.fields or source.fields[name][1] != kind:
            raise ValueError(key + " exige Autoload.campo do tipo " + kind)
        return source.field_ref(name, False).code

    storm = (event_data or {}).get("storm")
    if storm:
        value = uniform(storm, "c3d_storm")
        code.append(f"s.ocean.storm = clamp({value}, 0.0f, 1.0f);")
    weather = (event_data or {}).get("atmosphere")
    if weather:
        slot = paths.get(weather["lamp"])
        if slot is None or slot >= len(objects) or "radius" not in objects[slot]:
            raise ValueError("c3d_lamp exige um CharacterBody3D exportado")
        weather = dict(weather, slot=slot)
        if weather.get("target") or weather.get("warning"):
            target = uniform(weather.get("target", ""), "c3d_atmosphere.target", "Vector3")
            warning = uniform(weather.get("warning", ""), "c3d_atmosphere.warning")
            code += [f"s.weather.target = {target}.world();", f"s.weather.warning = {warning};"]
        for key in ("clock", "rain", "strike"):
            value = uniform(weather[key], "c3d_atmosphere." + key)
            code.append(f"s.weather.{key} = {value};")
    receivers = {(path, name): (symbol, ret) for path, slot in paths.items() if slot in scene
                 for name, (symbol, params, ret, _) in scene[slot].methods.items()
                 if params == ["int","int","float"]}
    handlers = {(path, name): symbol for path, slot in paths.items() if slot in scene
                for name, (symbol, params, ret, _) in scene[slot].methods.items()
                if not params and ret == "void" and name not in CALLBACKS}
    return Behavior(fields, code, events.input_used, shared=shared, tap=events.tap, atmosphere=weather or {},
                    handlers=handlers, receivers=receivers, before_process=before_process)


def compile_scene(objects, event_data=None, instances=None):
    # Unidade isolada para testes de controlador sem pacote nem tela.
    behavior = compile_behavior(objects, event_data, instances if instances is not None else [])
    return "\n".join([
        "#ifdef C3D_DECLARE_STATE", "#define C3D_SCRIPT_STATE C3DScriptState",
        "struct C3DScriptState { bool ready; int next;", *behavior.shared, *behavior.fields, "};", "#else",
        "[[maybe_unused]] const bool boot = !s.scripts.ready;",
        "[[maybe_unused]] auto& vars = s.scripts;", *behavior.steps, "#endif", ""
    ])


def compile_script(obj, slot):
    return compile_scene([{}] * slot + [obj])
