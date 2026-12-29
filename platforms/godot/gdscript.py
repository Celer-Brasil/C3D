"""GDScript restrito -> C++ para CLRN. Somente simbolos gerados e literais validados."""
import ast
from dataclasses import dataclass
from graphlib import TopologicalSorter, CycleError
import math
import posixpath
import re

from .events import Events, Signal

TYPES = {"float": "float", "int": "int64_t", "bool": "bool", "void": "void"}
VECTORS = {"Vector2": 2, "Vector3": 3}
TYPES.update(Vector2="GDVector", Vector3="GDVector", Node3D="int")
DIRECTIONS = {"ZERO": [0, 0, 0], "ONE": [1, 1, 1], "RIGHT": [1, 0, 0], "LEFT": [-1, 0, 0],
              "UP": [0, 1, 0], "DOWN": [0, -1, 0], "FORWARD": [0, 0, -1], "BACK": [0, 0, 1]}
MATH = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
AXES = {("ui_left", "ui_right"): "axisX", ("ui_up", "ui_down"): "axisZ"}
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
    if isinstance(node, ast.Name) and node.id in ("float", "int", "bool", *VECTORS, default):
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
        self.definitions = []
        self.events = events
        self.acoustics, self.controls = {}, {}
        self.moves = False
        self.path = script.get("path", obj.get("path", ""))
        self.timers, self.templates, self.instances = {}, {}, {}
        self.offset = script.get("offset", [0, 0, 0])
        self.actor = "radius" in obj
        base = "CharacterBody3D" if self.actor else "MeshInstance3D"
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
            if not self.methods or self.actor and "_physics_process" not in self.methods:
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
                   (self.refs, self.timers, self.templates, self.instances, self.controls, self.acoustics))

    def target(self, node):
        if isinstance(node, ast.Name) and node.id == "self":
            return self.slot
        if isinstance(node, ast.Name) and node.id in self.refs:
            return self.refs[node.id]
        raise ValueError("use uma referencia @onready")

    def visible_slot(self, node):
        if isinstance(node, ast.Name) and node.id == "visible":
            return self.slot
        if isinstance(node, ast.Attribute) and node.attr == "visible":
            return self.target(node.value)
        return None

    def expr(self, node):
        if isinstance(node, ast.Constant):
            return literal(node.value)
        if isinstance(node, ast.Name) and node.id in self.names:
            return self.names[node.id]
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            source = node.value.id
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
            if source in self.timers and node.attr == "time_left":
                return Value(f"max(0.0f, {self.timers[source]}.left)", "float")
            if source in self.instances and node.attr == "position":
                return Value(f"vars.{self.instances[source][0]}", "Vector3")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in VECTORS and not node.keywords:
            return vector(node.func.id, [self.expr(arg).as_type("float") for arg in node.args])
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
                raise ValueError("compare componentes de vetores")
            if "void" in (a.kind, b.kind) or (
                    {a.kind, b.kind} & {"bool", "Node3D"} and not (a.kind == b.kind and op in ("==", "!="))):
                raise ValueError("comparacao invalida")
            return Value(f"({a.code} {op} {b.code})", "bool")
        if self.method is not None:
            if isinstance(node, ast.Name) and node.id in self.refs:
                return Value(str(self.refs[node.id]), "Node3D")
            if isinstance(node, ast.Name) and node.id == "position":
                return vector("Vector3", [f"({sign}o.pos.{axis} + {number(self.offset[i])})"
                                          for axis, sign, i in POSITION.values()])
            slot = self.visible_slot(node)
            if slot is not None:
                return Value(f"s.slotVisible({slot})", "bool")
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id == "position" and node.attr in POSITION):
                axis, sign, index = POSITION[node.attr]
                return Value(f"({sign}o.pos.{axis} + {number(self.offset[index])})", "float")
            if isinstance(node, ast.Call) and not node.keywords:
                return self.call(node)
        raise ValueError("expressao nao suportada: " + ast.unparse(node))

    def call(self, node):
        target, name = self, ast.unparse(node.func)
        if name == "Input.get_axis" and self.actor and all(isinstance(a, ast.Constant) for a in node.args):
            axes = tuple(a.value for a in node.args)
            if axes in AXES:
                return Value(AXES[axes], "float")
        if name == "is_instance_valid" and len(node.args) == 1 and isinstance(node.args[0], ast.Name):
            key = node.args[0].id
            if key in self.instances:
                return Value("vars." + self.instances[key][0] + "Live", "bool")
        if isinstance(node.func, ast.Attribute):
            method = node.func.attr
            owner = node.func.value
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
        return (f"moveActor(scratch, o, {number(radius)}, -velz*dt, -velx*dt, "
                "[&]([[maybe_unused]] Vec& pos) { " + " ".join(contacts) + " });")

    def statement(self, stmt, nested):
        if isinstance(stmt, ast.AnnAssign) and self.declarations.get(stmt.lineno) == "var":
            name = stmt.target.id
            if name in self.names or self.reserved(name):
                raise ValueError("nome local repetido: " + name)
            init = self.expr(stmt.value)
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
                if dest.attr == "visible":
                    field, value = f"show{index}", self.expr(stmt.value).as_type("bool")
                elif (dest.attr == "text" and control["kind"] == "Label"
                      and isinstance(stmt.value, ast.Constant) and type(stmt.value.value) is str):
                    texts = control.setdefault("options", [control["text"]])
                    if stmt.value.value not in texts:
                        texts.append(stmt.value.value)
                    field, value = f"text{index}", texts.index(stmt.value.value)
                else:
                    raise ValueError("use visible ou texto literal de Label")
                return f"if (vars.{field} != {value}) {{ vars.{field} = {value}; s.valid = 0; }}"
            val = self.expr(stmt.value)
            if isinstance(dest, ast.Name) and dest.id in self.names:
                ref = self.names[dest.id]
                if not ref.writable:
                    raise ValueError("destino somente leitura")
                if op:
                    val = arithmetic(ref, op, val)
                return f"{ref.code} = {val.as_type(ref.kind)};"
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
            if path == "position" or path.startswith("position."):
                self.moves = True
            if path == "position" and not self.actor and (not op or isinstance(op, (ast.Add, ast.Sub))):
                code = val.as_type("Vector3")
                if op:
                    return f"o.pos = o.pos {MATH[type(op)]} ({code}).world();"
                return f"o.pos = ({code} - {literal(self.offset).code}).world();"
            if path in ("velocity.x", "velocity.z") and self.actor and self.method == "_physics_process":
                if op or nested or self.moved or path in self.velocity:
                    raise ValueError("atribua cada eixo uma vez antes de move_and_slide")
                self.velocity.add(path)
                return f"const float vel{path[-1]} = {val.as_type('float')};"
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
            if name == "rotate_y" and not self.actor and len(call.args) == 1 and not call.keywords:
                if self.instances:
                    raise ValueError("pai de instancia nao pode girar")
                self.moves = True
                rad = self.expr(call.args[0]).as_type("float")
                return f"o.yaw = int16_t(o.yaw + int16_t(toInt({rad} * 10430.37835f)));"
            if name == "move_and_slide" and not call.args and not call.keywords:
                if len(self.velocity) != 2 or nested or self.moved:
                    raise ValueError("defina velocity.x e velocity.z antes de move_and_slide()")
                self.moved = True
                return self.move()
            return self.expr(call).as_type("void") + ";"
        raise ValueError("instrucao nao suportada")

    def block(self, statements, nested=False):
        saved = self.names
        self.names = saved.copy()
        code, returns = [], False
        for stmt in statements:
            self.line = stmt.lineno
            if returns:
                raise ValueError("codigo depois de return")
            if isinstance(stmt, ast.If):
                code.append("if (" + self.expr(stmt.test).as_type("bool") + ") {")
                yes, a = self.block(stmt.body, True)
                code.extend(yes)
                if stmt.orelse:
                    code.append("} else {")
                    no, b = self.block(stmt.orelse, True)
                    code.extend(no)
                    returns = a and b
                code.append("}")
            else:
                code.append(self.statement(stmt, nested))
                returns = isinstance(stmt, ast.Return)
        self.names = saved
        return code, returns

    def emit(self, name):
        symbol, params, self.ret, fn = self.methods[name]
        self.method, self.line = name, fn.lineno
        self.velocity, self.moved, self.dependencies = set(), False, set()
        self.names = dict(self.constants)
        for field, (key, typ, _) in self.fields.items():
            self.names[field] = Value("vars." + key, typ, self.ret == "void")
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
        return "\n".join([start, obj, *lines, "};"])


@dataclass
class Behavior:
    fields: list
    steps: list


def compile_behavior(objects, event_data, instances):
    events = Events(event_data or {})
    finish = []
    # O personagem e a malha centrada compartilham um slot. O controlador
    # pertence ao corpo, e nao ao filho que fornece os vertices.
    paths = {}
    for i, obj in enumerate(objects):
        path = obj.get("script", {}).get("path", obj.get("path"))
        if path:
            paths[path] = i
    scene = {}
    for i, obj in enumerate(objects):
        if "script" in obj:
            scene[i] = Script(scene, i, objects, paths, events)
    events.bind(scene, paths)
    fields, init, bodies, locations, constants = [], [], {}, {}, []
    callbacks = {key: [] for key in CALLBACKS}
    graph = TopologicalSorter()
    for script in scene.values():
        constants.extend(script.definitions)
        for key, typ, code in script.fields.values():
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
        if control["kind"] == "Label":
            fields.append(f"int text{i};")
            init.append(f"vars.text{i} = 0;")
    for i, audio in enumerate((event_data or {}).get("audio", [])):
        if audio["auto"]:
            init.append(f"sound = {i+1};")
    code = [*constants, *ordered, "if (!s.scripts.ready) {", *init, "s.scripts.ready = true;",
            *callbacks["_ready"], "}", *steps, *callbacks["_physics_process"], *callbacks["_process"], *finish]
    return Behavior(fields, code)


def compile_scene(objects, event_data=None, instances=None):
    # Unidade isolada para testes de controlador sem pacote nem tela.
    behavior = compile_behavior(objects, event_data, instances if instances is not None else [])
    return "\n".join([
        "#ifdef C3D_DECLARE_STATE", "#define C3D_SCRIPT_STATE C3DScriptState",
        "struct C3DScriptState { bool ready; int next;", *behavior.fields, "};", "#else",
        "[[maybe_unused]] auto& vars = s.scripts;", *behavior.steps, "#endif", ""
    ])


def compile_script(obj, slot):
    return compile_scene([{}] * slot + [obj])
