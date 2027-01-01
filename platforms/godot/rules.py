"""Metodos GDScript de regras puras para modulos ES5 da C3D.

O chamador fornece os campos do estado e as constantes ja avaliadas pelo
Godot. O compilador aceita somente operacoes conhecidas, sem executar a fonte.
"""
import ast
import json
import re
import textwrap


RUNTIME = """
function gdEq(a,b) {
    if(a===b) return true;
    if(!Array.isArray(a)||!Array.isArray(b)||a.length!==b.length) return false;
    for(var i=0;i<a.length;i++) if(!gdEq(a[i],b[i])) return false;
    return true;
}
function gdCount(a,b) {
    var count=0;
    for(var i=0;i<a.length;i++) if(gdEq(a[i],b)) count++;
    return count;
}
function gdFind(a,b) {
    for(var i=0;i<a.length;i++) if(gdEq(a[i],b)) return i;
    return -1;
}
function gdHas(a,b) {
    if(Array.isArray(a)) return gdFind(a,b)>=0;
    if(typeof a==="string") return a.indexOf(b)>=0;
    return Object.prototype.hasOwnProperty.call(a,b);
}
function gdErase(a,b) { var i=gdFind(a,b); if(i>=0) a.splice(i,1); }
function gdGet(a,k,b) { return Object.prototype.hasOwnProperty.call(a,k)?a[k]:b; }
function gdAdd(a,b) { return Array.isArray(a)?(a.length===3?[a[0]+b[0],a[1]+b[1],a[2]+b[2]]:[a[0]+b[0],a[1]+b[1]]):a+b; }
function gdMul(a,b) { return Array.isArray(a)?(a.length===3?[a[0]*b,a[1]*b,a[2]*b]:[a[0]*b,a[1]*b]):a*b; }
function gdInside(x,y,w,h,p) { return p[0]>=x&&p[1]>=y&&p[0]<x+w&&p[1]<y+h; }
function gdPosmod(x,n) {
    if(!n) throw Error("posmod: divisor zero");
    var r=x%n;
    return r===0 ? 0 : (r<0)!==(n<0) ? r+n : r;
}
function gdInt(x) { return x<0?Math.ceil(x):Math.floor(x); }
"""
OPS = {ast.Sub: "-", ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^",
       ast.LShift: "<<", ast.RShift: ">>", ast.Mod: "%", ast.Lt: "<", ast.Gt: ">",
       ast.LtE: "<=", ast.GtE: ">="}
CALLS = {"posmod": ("gdPosmod", 2), "str": ("String", 1), "int": ("gdInt", 1), "float": ("Number", 1),
         "mini": ("Math.min", 2), "maxi": ("Math.max", 2), "absi": ("Math.abs", 1)}
SCALAR_CALLS = {"is_finite": ("isFinite",1), "absf": ("Math.abs",1), "sin": ("Math.sin",1), "cos": ("Math.cos",1),
                "atan2": ("Math.atan2",2), "sqrt": ("Math.sqrt",1), "ceili": ("Math.ceil",1),
                "minf": ("Math.min",2), "maxf": ("Math.max",2)}
SCALAR_OPS = {ast.Add:"+", ast.Mult:"*", ast.Div:"/", ast.Eq:"===", ast.NotEq:"!=="}
VECTORS = {"RIGHT": [1,0], "LEFT": [-1,0], "UP": [0,-1], "DOWN": [0,1], "ZERO": [0,0]}


def _parse(body):
    lines = []
    for line in textwrap.dedent(body).splitlines():
        line = re.sub(r'^(\s*)var (\w+)\s*(?::[\w\[\] ]*)?=', r'\1\2 =', line)
        line = re.sub(r'^(\s+)("[A-Za-z0-9_]+"(?:,\s*"[A-Za-z0-9_]+")*):\s*$',
                      lambda m: m[1] + "case " + m[2].replace(",", " |") + ":", line)
        lines.append(line)
    return ast.parse("\n".join(lines))


class Method:
    def __init__(self, fields, constants, methods, scalar=False):
        self.scalar = scalar
        self.fields = fields
        self.constants = constants
        self.methods = methods
        self.locals = set()
        self.callbacks = set()
        self.loops = 0

    def binary(self, op, a, b):
        if self.scalar and type(op) in SCALAR_OPS:
            return f"({a}{SCALAR_OPS[type(op)]}{b})"
        if isinstance(op, (ast.Add, ast.Mult, ast.Eq, ast.NotEq)):
            fn = {ast.Add: "gdAdd", ast.Mult: "gdMul", ast.Eq: "gdEq", ast.NotEq: "!gdEq"}[type(op)]
            return f"{fn}({a},{b})"
        if isinstance(op, (ast.In, ast.NotIn)):
            return ("!" if isinstance(op, ast.NotIn) else "") + f"gdHas({b},{a})"
        if type(op) not in OPS:
            raise ValueError("Operador sem suporte: " + type(op).__name__)
        return f"({a}{OPS[type(op)]}{b})"

    def expr(self, node):
        e = self.expr
        if isinstance(node, ast.Constant) and type(node.value) in (int, float, str):
            return json.dumps(node.value, ensure_ascii=False)
        if isinstance(node, ast.Dict):
            keys = set()
            fields = []
            for key, value in zip(node.keys, node.values):
                if not isinstance(key, ast.Constant) or not isinstance(key.value, str) or key.value == "__proto__":
                    raise ValueError("Dicionario: use chaves de texto literais")
                if key.value in keys:
                    raise ValueError("Dicionario: chave repetida " + key.value)
                keys.add(key.value)
                fields.append(e(key) + ":" + e(value))
            return "{" + ",".join(fields) + "}"
        if isinstance(node, ast.List):
            return "[" + ",".join(map(e, node.elts)) + "]"
        if isinstance(node, ast.Name):
            n = node.id
            if n == "PI":
                return "Math.PI"
            if n in ("true", "false", "null"):
                return n
            if n in self.locals:
                return "_" + n
            if n in self.fields:
                return "m." + self.fields[n]
            if n in self.constants:
                return "gdConst." + n
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "Vector2i" and node.attr in VECTORS:
                return json.dumps(VECTORS[node.attr])
            if node.attr in ("x","y","z"):
                return e(node.value) + "[" + str("xyz".index(node.attr)) + "]"
            if node.attr.isidentifier() and not node.attr.startswith("_"):
                return e(node.value) + "." + node.attr
        if isinstance(node, ast.Subscript):
            return f"{e(node.value)}[{e(node.slice)}]"
        if isinstance(node, ast.BinOp):
            return self.binary(node.op, e(node.left), e(node.right))
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            op, right = node.ops[0], node.comparators[0]
            # JSON so tem um tipo numerico no ES5. Nao simular int vs float.
            left = node.left
            if (isinstance(op, (ast.In, ast.NotIn)) and isinstance(left, ast.Call)
                    and isinstance(left.func, ast.Name) and left.func.id == "typeof"
                    and len(left.args) == 1 and not left.keywords and isinstance(right, ast.List)
                    and len(right.elts) == 2 and all(isinstance(t, ast.Name) for t in right.elts)
                    and {t.id for t in right.elts} == {"TYPE_INT", "TYPE_FLOAT"}):
                test = "!==" if isinstance(op, ast.NotIn) else "==="
                return f'(typeof {e(left.args[0])}{test}"number")'
            if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(right, ast.Name):
                a = e(left)
                checks = {"Dictionary": f'(Object.prototype.toString.call({a})==="[object Object]")',
                          "Array": f"Array.isArray({a})", "String": f'(typeof {a}==="string")',
                          "bool": f'(typeof {a}==="boolean")'}
                if right.id in checks:
                    return ("!" if isinstance(op, ast.IsNot) else "") + checks[right.id]
            return self.binary(op, e(left), e(right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.Not)):
            return ("(-" if isinstance(node.op, ast.USub) else "(!") + e(node.operand) + ")"
        if isinstance(node, ast.BoolOp):
            return "(" + ("&&" if isinstance(node.op, ast.And) else "||").join(map(e, node.values)) + ")"
        if isinstance(node, ast.IfExp):
            return f"({e(node.test)}?{e(node.body)}:{e(node.orelse)})"
        if isinstance(node, ast.Call) and not node.keywords:
            args = list(map(e, node.args))
            f = node.func
            if isinstance(f, ast.Name):
                if f.id in self.methods and len(args) == len(self.methods[f.id]):
                    return "gd_" + f.id + "(" + ",".join(["m", *args]) + ")"
                if f.id in SCALAR_CALLS and len(args) == SCALAR_CALLS[f.id][1]:
                    return SCALAR_CALLS[f.id][0] + "(" + ",".join(args) + ")"
                if f.id == "deg_to_rad" and len(args) == 1:
                    return "(" + args[0] + "*(Math.PI/180))"
                if f.id in ("clampf","clampi") and len(args) == 3:
                    return f"Math.max({args[1]},Math.min({args[0]},{args[2]}))"
                if f.id in CALLS and len(args) == CALLS[f.id][1]:
                    return CALLS[f.id][0] + "(" + ",".join(args) + ")"
                if f.id == "Vector2i" and len(args) == 2:
                    return "[" + ",".join(args) + "]"
            if isinstance(f, ast.Attribute):
                v = f.value
                # O adaptador injeta a consulta de fisica. Nunca resolver nomes de metodos em tempo de execucao.
                if f.attr == "call":
                    if not isinstance(v, ast.Name) or v.id not in self.callbacks:
                        raise ValueError("Use .call() apenas em um parametro Callable")
                    return e(v) + "(" + ",".join(args) + ")"
                if f.attr == "has_point" and isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "Rect2i" and len(v.args) == 4 and len(args) == 1:
                    return "gdInside(" + ",".join(map(e, v.args)) + "," + args[0] + ")"
                a = e(v)
                if not args and f.attr == "keys":
                    return f"Object.keys({a})"
                if not args and f.attr in ("size","length","back","pop_front","pop_back","duplicate","clear"):
                    return {"size":a+".length", "length":a+".length", "back":a+"["+a+".length-1]",
                            "pop_front":a+".shift()", "pop_back":a+".pop()", "duplicate":a+".slice()",
                            "clear":f"({a}.length=0)"}[f.attr]
                if len(args) == 1 and f.attr == "has":
                    return f"gdHas({a},{args[0]})"
                if len(args) == 1 and f.attr == "push_front":
                    return f"{a}.unshift({args[0]})"
                if len(args) == 1 and f.attr in ("append","erase","find"):
                    b = args[0]
                    return {"append":f"{a}.push({b})", "erase":f"gdErase({a},{b})",
                            "find":f"gdFind({a},{b})"}[f.attr]
                if f.attr == "count" and len(args) == 1:
                    return f"gdCount({a},{args[0]})"
                if f.attr == "split" and len(args) == 1 and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str) and node.args[0].value:
                    return f"{a}.split({args[0]})"
                if len(args) == 1 and f.attr == "get":
                    return f"gdGet({a},{args[0]},null)"
                if len(args) == 2 and f.attr == "get":
                    return f"gdGet({a},{args[0]},{args[1]})"
        raise ValueError("Expressao sem suporte: " + ast.unparse(node))

    def block(self, body):
        return "{\n" + "\n".join(self.statement(n) for n in body) + "\n}"

    def statement(self, node):
        e = self.expr
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            return e(node.targets[0]) + "=" + e(node.value) + ";"
        if isinstance(node, ast.AugAssign):
            target = e(node.target)
            return target + "=" + self.binary(node.op, target, e(node.value)) + ";"
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            return e(node.value) + ";"
        if isinstance(node, ast.Return):
            return "return" + (" " + e(node.value) if node.value else "") + ";"
        if isinstance(node, ast.Continue):
            return "continue;"
        if isinstance(node, ast.Break):
            return "break;"
        if isinstance(node, ast.If):
            return "if(" + e(node.test) + ")" + self.block(node.body) + ("else" + self.block(node.orelse) if node.orelse else "")
        if isinstance(node, ast.Match):
            blocks = []
            for case in node.cases:
                patterns = case.pattern.patterns if isinstance(case.pattern, ast.MatchOr) else [case.pattern]
                if case.guard or any(not isinstance(p, ast.MatchValue) for p in patterns):
                    raise ValueError("Use match de valores literais")
                test = "||".join(e(node.subject) + "===" + e(p.value) for p in patterns)
                blocks.append("if(" + test + ")" + self.block(case.body))
            return "else ".join(blocks)
        if isinstance(node, ast.While) and not node.orelse:
            return "while(" + e(node.test) + ")" + self.block(node.body)
        if isinstance(node, ast.For) and not node.orelse and isinstance(node.target, ast.Name):
            x, it = e(node.target), node.iter
            if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range" and len(it.args) in (1,2):
                start = "0" if len(it.args) == 1 else e(it.args[0])
                return f"for({x}={start};{x}<{e(it.args[-1])};{x}++)" + self.block(node.body)
            self.loops += 1
            i = "idx" + str(self.loops)
            return f"for(var {i}=0;{i}<{e(it)}.length;{i}++){{{x}={e(it)}[{i}];" + self.block(node.body) + "}"
        raise ValueError("Instrucao sem suporte: " + ast.unparse(node))

    def emit(self, name, body):
        tree = _parse(body)
        args = self.methods[name]
        self.callbacks = {arg for arg, kind in args.items() if kind == "Callable"}
        declared = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        self.locals = set(args) | (declared - self.fields.keys())
        defs = sorted(self.locals - set(args))
        header = "function gd_" + name + "(m" + "".join(",_" + arg for arg in args) + ")"
        code = self.block(tree.body)
        if defs:
            code = "{var " + ",".join("_" + n for n in defs) + ";" + code[1:]
        return header + code


def _methods(source, names):
    found = {}
    pattern = r'^func (\w+)\(([^)]*)\)(?: -> [\w\[\]]+)?:\n((?:(?:[ \t]+[^\n]*)?\n)+)'
    for name, args, body in re.findall(pattern, source.rstrip()+"\n", re.M):
        if name in names:
            params = {}
            for arg in args.split(","):
                if arg.strip():
                    key, _, kind = arg.partition(":")
                    params[key.strip()] = kind.strip()
            found[name] = (params, body)
    if set(found) != set(names):
        raise ValueError("Metodos ausentes: " + str(set(names)-found.keys()))
    return found


def compile_resource(source, profile, public, *, internal=(), scalar=True):
    """Objeto ES5 isolado para um Resource. Requer o preambulo de compile_methods no modulo."""
    names = [*public, *internal]
    if not public or len(set(names)) != len(names):
        raise ValueError("Interface vazia ou com metodos repetidos")
    found = _methods(source, names)
    code = compile_methods(source, names, {k:k for k in profile}, {}, scalar=scalar, prelude=False)
    data = json.dumps(profile, ensure_ascii=False, allow_nan=False, separators=(",",":"))
    exports = []
    for name in public:
        args = ",".join("a"+str(i) for i in range(len(found[name][0])))
        extra = "," + args if args else ""
        exports.append(f"{name}:function({args}){{return gd_{name}(m{extra});}}")
    return "(function(){\nvar m="+data+";\n"+code+"\nreturn {"+",".join(exports)+"};\n})()"


def compile_methods(source, names, fields, constants, *, scalar=False, prelude=True):
    """Apenas os metodos declarados na interface sao levados para o dispositivo."""
    found = _methods(source, names)
    if not prelude and constants:
        raise ValueError("Defina as constantes no primeiro grupo do modulo")
    result = [RUNTIME, "var gdConst=" + json.dumps(constants, separators=(",",":")) + ";"] if prelude else []
    # No modo escalar os operadores sao os numericos do ES5, sem despacho por
    # tipo a cada quadro. Use divisao real e operandos escalares neste perfil.
    gen = Method(fields, constants, {k: v[0] for k, v in found.items()}, scalar)
    for name in names:
        try:
            result.append(gen.emit(name, found[name][1]))
        except (ValueError, SyntaxError) as exc:
            raise ValueError(f"GDScript: {name}: {exc}") from exc
    return "\n".join(result)
