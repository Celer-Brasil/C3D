"""GDScript restrito -> C++ para CLRN. Somente simbolos gerados e literais validados."""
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


def annotation(node, default):
    if node is None:
        return default
    if isinstance(node, ast.Name) and node.id in ("float", "int", "bool", *VECTORS, "PackedVector3Array", default):
        return node.id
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


def parse(source):
    # A AST preserva linhas e blocos. Cada no e validado antes de emitir codigo.
    lines, declarations = [], {}
    for i, raw in enumerate(source.splitlines(), 1):
        line = raw.partition("#")[0].rstrip()
        line = re.sub(r"^@export_range\([^)]*\)\s+var ", "@export var ", line)
        signal = re.fullmatch(r"signal\s+(\w+)\s*(\(.*\))?", line)
        if signal:
            declarations[i] = "signal"
            line = f"def {signal[1]}{signal[2] or '()'}: pass"
        if re.fullmatch(r"@export var \w+\s*:\s*PackedScene|var \w+\s*:\s*MeshInstance3D", line):
            line += " = None"
        empty = re.fullmatch(r"(\s*(?:@export )?var\s+\w+\s*:\s*)(bool|int|float|Vector2|Vector3)", line)
        if empty:
            line += " = " + {"bool": "false", "int": "0", "float": "0.0", "Vector2": "Vector2.ZERO", "Vector3": "Vector3.ZERO"}[empty[2]]
        match = re.fullmatch(r'(\s*)(@export var|@onready var|var|const)\s+(\w+)\s*(?::\s*(\w*)\s*)?=\s*(.+)', line)
        if match:
            indent, kind, name, hint, value = match.groups()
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
        lines.append(line)
    return ast.parse("\n".join(lines)).body, declarations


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
            for item in items:
                self.line = item.lineno
                if isinstance(item, ast.Expr) and isinstance(item.value, ast.Name) and item.value.id in (
                        "extends_" + base, "extends_Node3D"):
                    continue
                if isinstance(item, ast.FunctionDef):
                    if self.declarations.get(item.lineno) == "signal":
                        params = [annotation(a.annotation, "float") for a in item.args.args]
                        if item.args.defaults or item.args.vararg or item.args.kwarg or item.args.kwonlyargs:
                            raise ValueError("use parametros simples no sinal")
                        events.signals[self.path, item.name] = Signal(params)
                    else:
                        self.declare_method(item)
                    continue
                if not isinstance(item, ast.AnnAssign) or item.lineno not in self.declarations:
                    raise ValueError("esperado extends, var, const ou func")
                name, kind = item.target.id, self.declarations[item.lineno]
                if name in self.fields or name in self.constants or self.reserved(name):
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
                    continue
                if kind == "@onready var":
                    rel = item.value.value
                    path = posixpath.normpath(posixpath.join(self.path, rel))
                    if rel.startswith("/"):
                        raise ValueError("use caminho relativo")
                    if self.actor and rel == obj.get("visual"):
                        self.visuals.add(name)
                        continue
                    if path not in paths and posixpath.dirname(path) in paths:
                        parent = paths[posixpath.dirname(path)]
                        body = objects[parent]
                        if body.get("buoyancy") and body.get("visual") == posixpath.basename(path):
                            self.hulls[name] = parent
                            continue
                    if path in events.audio:
                        self.acoustics[name] = events.audio[path]
                        continue
                    if path in events.hud:
                        self.controls[name] = events.hud[path]
                        continue
                    if path in events.timer_names:
                        self.timers[name] = events.timer_names[path]
                        continue
                    if rel.startswith("/") or path not in paths:
                        raise ValueError("no ausente da cena exportada: " + rel)
                    self.refs[name] = paths[path]
                    continue
                init = self.expr(item.value)
                hint = annotation(item.annotation, "auto")
                typ = init.kind if hint == "auto" else hint
                code = init.as_type(typ)
                if kind == "const":
                    key = f"n{slot}c{len(self.definitions)}"
                    self.definitions.append(f"[[maybe_unused]] const {TYPES[typ]} {key} = {code};")
                    self.constants[name] = Value(key, typ)
                else:
                    if kind == "@export var":
                        if name not in script["params"]:
                            raise ValueError("parametro ausente no Inspector: " + name)
                        value = script["params"][name]
                        if typ == "int" and type(value) is float and value.is_integer():
                            value = int(value)
                        code = literal(value).as_type(typ)
                    self.fields[name] = (f"n{slot}v{len(self.fields)}", typ, code)
            if self.singleton is not None:
                if self.refs or any(k in CALLBACKS for k in self.methods):
                    raise ValueError("use Autoload de dados com metodos comuns, sem callbacks")
            elif not self.methods or self.actor and "_physics_process" not in self.methods:
                raise ValueError("falta funcao ou _physics_process do personagem")
        except (SyntaxError, ValueError) as exc:
            raise ValueError(f"{self.file}:{getattr(exc, 'lineno', self.line)}: {exc}") from exc

    def declare_method(self, fn):
        args = fn.args
        if (fn.decorator_list or args.defaults or args.vararg or args.kwarg or args.kwonlyargs
                or args.posonlyargs or fn.name in self.methods):
            raise ValueError("assinatura de funcao nao suportada")
        params = ["Node3D" if isinstance(a.annotation, ast.Name) and a.annotation.id == "Node3D"
                  else annotation(a.annotation, "float") for a in args.args]
        ret = annotation(fn.returns, "void")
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
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE:
            a, b = self.expr(node.left), self.expr(node.comparators[0])
            op = COMPARE[type(node.ops[0])]
            if a.kind in VECTORS or b.kind in VECTORS:
                if a.kind != b.kind or op not in ("==", "!="):
                    raise ValueError("compare vetores da mesma dimensao")
                return Value(f"({a.code} {op} {b.code})", "bool")
            if "void" in (a.kind, b.kind) or (
                    {a.kind, b.kind} & {"bool", "Node3D"} and not (a.kind == b.kind and op in ("==", "!="))):
                raise ValueError("comparacao invalida")
            return Value(f"({a.code} {op} {b.code})", "bool")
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

    def call(self, node):
        target, name = self, ast.unparse(node.func)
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
            typ = annotation(stmt.annotation, "auto")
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
        try:
            values = [ast.literal_eval(arg) for arg in args]
        except (ValueError, TypeError) as exc:
            raise ValueError("use inteiros literais no laco") from exc
        if not 1 <= len(values) <= 3 or any(type(x) is not int or abs(x) > 1000000 for x in values):
            raise ValueError("use range com um a tres inteiros literais")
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

    def block(self, statements, nested=False, in_loop=False):
        saved = self.names
        self.names = saved.copy()
        code, returns = [], False
        for stmt in statements:
            self.line = stmt.lineno
            if returns:
                raise ValueError("codigo depois de return")
            if isinstance(stmt, ast.If):
                code.append("if (" + self.expr(stmt.test).as_type("bool") + ") {")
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
            else:
                code.append(self.statement(stmt, nested))
                returns = isinstance(stmt, ast.Return)
        self.names = saved
        return code, returns

    def emit(self, name):
        symbol, params, self.ret, fn = self.methods[name]
        self.method, self.line = name, fn.lineno
        self.moved, self.dependencies = False, set()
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
            *callbacks["_ready"], "}", *steps, *callbacks["_physics_process"], *callbacks["_process"], *finish]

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
    return Behavior(fields, code, events.input_used, shared=shared, tap=events.tap, atmosphere=weather or {})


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
