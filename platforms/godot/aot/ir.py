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
    "InputEventMouseButton": "EVENT",
    "InputEventScreenTouch": "SCREEN_TOUCH",
    "InputEventScreenDrag": "SCREEN_DRAG",
    "Dictionary": "DICT",
}
SPACE_METHODS = set(
    """is_stopped get_contact_count get_license_text apply_central_impulse
get_axis get_rid is_action_just_pressed length_squared get_euler rotated deg_to_rad reset_physics_interpolation look_at_from_position look_at is_action_just_released is_colliding length distance_to dot has resize pick_random
abs clampf lerp lerpf move_toward linear_to_db load print_debug push_error push_warning""".split()
)
RAY_FIELDS = (
    "from", "to", "collision_mask", "exclude", "collide_with_bodies",
    "collide_with_areas", "hit_from_inside", "hit_back_faces",
)
METHODS = set(
    """get_node get_node_or_null has_node get_parent get_child_count is_ancestor_of
is_inside_tree is_queued_for_deletion get_child get_children add_child move_child queue_free instantiate
get_tree change_scene_to_file quit get_viewport get_viewport_rect get_visible_rect
hide show start stop play get_action_strength is_action_pressed
size is_empty append push_back clear erase shuffle pop_back duplicate slice filter any
normalized connect emit to_lower get file_exists open get_open_error get_as_text store_string
new parse get_data stringify clamp len randf randf_range randi_range str typeof maxi mini wrapi""".split()
)


def fields(s):
    matches = [m for m in TOKEN.finditer(s) if m[1]]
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
    return result + [s[start:]]


def quote(s):
    if "\0" in s:
        raise ValueError("NUL em texto")
    return json.dumps(s, ensure_ascii=False)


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

    def slot(self, token):
        if token not in self.slots:
            self.slots[token] = f"f[{self.count}]"
            self.count += 1
        return self.slots[token]

    def val(self, s):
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
        if c == "<RenderingServer>" or self.p.spatial and c in ("<Engine>", "<PhysicsServer3D>"):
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
            if path in self.p.scenes:
                return f"resource({self.p.scenes[path]})"
            if self.p.spatial and path in self.p.ids:
                return f"integer({self.p.ids[path]})"
            textures = self.p.data["textures"]
            return f"integer({textures[path] if path in textures else textures[uid]})"
        if m := re.fullmatch(r"(Vector2i?)\((.*)\)", c):
            x, y = json.loads("[" + m[2] + "]")
            return f"vec({float(x)}f,{float(y)}f,{TYPES[m[1]]})"
        if self.p.spatial and (m := re.fullmatch(r"Vector3\((.*)\)", c)):
            return self.p.literal(json.loads("[" + m[1] + "]"))
        return self.p.literal(json.loads(c.removeprefix("&"), strict=False))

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
        if op == "cast" and self.p.spatial and d["type"] in self.p.ids:
            value = get("source")
            store(f"hasScript({value},{self.p.ids[d['type']]})?{value}:V{{}}")
        elif op == "cast" and self.p.spatial and d["type"] in self.p.node_types:
            value = get("source")
            store(f"hasType({value},K_{d['type']})?{value}:V{{}}")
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
            out(f"setAt({dest()},{get('index')}.num(),{get('source')});")
        elif op == "get":
            if d["source"].endswith(":Dictionary"):
                store(f"builtin({get('source')},M_get,{{{get('index')}}})")
            else:
                store(f"at({get('source')},{get('index')}.num())")
        elif op == "get_named" or op == "get_member":
            base = get("source") if op == "get_named" else "node(me)"
            if op == "get_named" and d["source"].endswith(":Dictionary"):
                store(f"builtin({base},M_get,{{text({quote(d['name'])})}})")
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
                store(f"({base}.t==COLOR?channel({base},{shift}):read({base},{self.p.prop(d['name'])}))")
            else:
                store(f"read({base},{self.p.prop(d['name'])})")
        elif op == "await":
            frame = self.frame_sources.pop(d["operand"], None)
            if not frame or self.loops:
                raise ValueError(
                    "await requer process_frame, physics_frame ou frame_post_draw fora de laços"
                )
            key = self.p.key(self.fn.name)
            index = len(self.waits) + 1
            self.waits.append(index)
            phase = {"process_frame": 0, "physics_frame": 1, "frame_post_draw": 2}[frame]
            out(
                f"f[0]=integer({index}); suspendFrame(me,{key},{phase},f,width); goto done; wake{index}:;"
            )
            store("V{}")
        elif op == "set_member":
            out(f"write(node(me),{self.p.prop(d['name'])},{get('value')});")
        elif op == "set_named":
            if self.p.spatial and d["target"].endswith(":PhysicsRayQueryParameters3D"):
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
            ty = d["type"]
            if self.p.spatial and ty in self.p.ids:
                store(f"boolean(hasScript({get('source')},{self.p.ids[ty]}))")
            elif self.p.spatial and ty in self.p.node_types:
                store(f"boolean(hasType({get('source')},K_{ty}))")
            else:
                store(f"boolean({get('source')}.t=={self.value_type(ty)})")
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
            "call_native_static",
            "call_native_static_validated",
            "call_self",
            "call_utility",
            "call_gdscript_utility",
        ):
            name = d.get("function", d.get("method", "")).split(".")[-1]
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
            if name == "new" and "<GDScriptNativeClass>" in d.get("base", ""):
                kind = d["target"].rsplit(":", 1)[-1]
                if self.p.spatial and kind == "PhysicsRayQueryParameters3D" and not a:
                    store("rayParameters(vec3(),vec3())")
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
                    store(f"builtin({base},M_{name},{argv})")
                else:
                    raise ValueError("chamada " + name)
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
                out(
                    f"{seq}={get('list')};{idx}=integer(0);{stop}=integer(length({seq}));{step}=integer(1);"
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
            out(f"{get('variable')}={seq}.t==ARRAY?at({seq},{idx}.i):{idx};")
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
        for i in range(self.fn.params):
            self.slot(("param", i + 3))
        lines = immediate_rays(self.fn.lines) if self.p.spatial else self.fn.lines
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
                raise ValueError(
                    f"{self.script.path}:{loc} {self.fn.name} {op} {d}: {e}"
                ) from e
        if self.loops or self.iterators or self.logical or self.ternary:
            raise ValueError("IR incompleta")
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
