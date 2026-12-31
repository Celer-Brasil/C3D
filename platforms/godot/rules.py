"""Metodos GDScript de regras puras para modulos ES5 da C3D.

O chamador fornece os campos do estado e as constantes ja avaliadas pelo
Godot. O compilador aceita somente operacoes conhecidas, sem executar a fonte.
"""
import ast
import json
import re
import textwrap


RUNTIME = r"""
function gdEq(a,b) {
    if(a===b) return true;
    if(!Array.isArray(a)||!Array.isArray(b)||a.length!==b.length) return false;
    for(var i=0;i<a.length;i++) if(!gdEq(a[i],b[i])) return false;
    return true;
}
function gdCount(a,b) {
    if(typeof a==="string") return gdCountStr(a,String(b));
    var count=0;
    for(var i=0;i<a.length;i++) if(gdEq(a[i],b)) count++;
    return count;
}
function gdFind(a,b) {
    if(typeof a==="string") return a.indexOf(b);
    for(var i=0;i<a.length;i++) if(gdEq(a[i],b)) return i;
    return -1;
}
function gdHas(a,b) {
    if(Array.isArray(a)) return gdFind(a,b)>=0;
    if(typeof a==="string") return a.indexOf(b)>=0;
    return Object.prototype.hasOwnProperty.call(a,b);
}
function gdErase(a,b) {
    if(typeof a==="string") return;
    if(!Array.isArray(a)) { delete a[b]; return; }
    var i=gdFind(a,b); if(i>=0) a.splice(i,1);
}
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
// Funcoes globais do Godot 4 com a mesma formula, para os dois compiladores ES5.
function gdSub(a,b) { return Array.isArray(a)?(a.length===3?[a[0]-b[0],a[1]-b[1],a[2]-b[2]]:[a[0]-b[0],a[1]-b[1]]):a-b; }
function gdRound(x) { return x<0?-Math.round(-x):Math.round(x); }
// Divisao do GDScript sem tipo estatico: inteira (truncada) quando os dois valores sao inteiros.
function gdDiv(a,b) { var q=a/b; return a%1===0 && b%1===0?gdInt(q):q; }
function gdMod(a,b) { return a%b; }
function gdFmod(x,y) { return x%y; }
function gdWrap(x,lo,hi) { return lo+gdPosmod(x-lo,hi-lo); }
function gdLerp(a,b,t) { return gdAdd(a,gdMul(gdSub(b,a),t)); }
function gdRemap(x,a,b,c,d) { return c+(x-a)*(d-c)/(b-a); }
function gdSmoothstep(a,b,x) { var t=Math.max(0,Math.min(1,(x-a)/(b-a))); return t*t*(3-2*t); }
function gdSnapped(x,s) { return s===0?x:Math.floor(x/s+0.5)*s; }
function gdEqApprox(a,b) { return a===b || Math.abs(a-b)<Math.max(1e-5,1e-5*Math.abs(a)); }
function gdZeroApprox(x) { return Math.abs(x)<1e-5; }
function gdRandRange(a,b) { return a+Math.random()*(b-a); }
function gdRandi() { return Math.floor(Math.random()*4294967296); }
function gdRandomize() {}
function gdRange(a,b,c) {
    var start=0,stop=a,step=1,n,r=[];
    if(arguments.length===2) { start=a; stop=b; }
    else if(arguments.length===3) { start=a; stop=b; step=c; }
    if(step>0) for(n=start;n<stop;n+=step) r.push(n);
    else if(step<0) for(n=start;n>stop;n+=step) r.push(n);
    return r;
}
function gdValues(d) { var r=[],k; for(k in d) if(Object.prototype.hasOwnProperty.call(d,k)) r.push(d[k]); return r; }
function gdSize(a) { return Array.isArray(a)||typeof a==="string"?a.length:a&&typeof a==="object"?Object.keys(a).length:0; }
function gdEmpty(a) { return gdSize(a)===0; }
function gdClear(a) {
    if(Array.isArray(a)) a.length=0;
    else for(var k in a) if(Object.prototype.hasOwnProperty.call(a,k)) delete a[k];
}
// Dictionary e iterado pela chave, como no Godot. Arrays e textos voltam como estao.
function gdIter(a) { return a&&typeof a==="object"&&!Array.isArray(a)?Object.keys(a):a; }
function gdBegins(s,p) { return s.indexOf(p)===0; }
function gdEnds(s,p) { return p.length===0 || s.lastIndexOf(p)===s.length-p.length; }
function gdReplace(s,a,b) { return a===""?s:s.split(a).join(b); }
function gdCountStr(s,a) {
    if(!a) return 0;
    var n=0,i=0;
    while((i=s.indexOf(a,i))>=0) { n++; i+=a.length; }
    return n;
}
function gdPad(s,n) { s=String(s); return s.length>=n?s:Array(n-s.length+1).join("0")+s; }
function gdRepeat(s,n) { return n>0?Array(n+1).join(s):""; }
function gdTrimPrefix(s,p) { return s.indexOf(p)===0?s.slice(p.length):s; }
function gdTrimSuffix(s,p) { return p && s.lastIndexOf(p)===s.length-p.length?s.slice(0,s.length-p.length):s; }
function gdToInt(s) { var v=parseInt(s,10); return isNaN(v)?0:gdInt(v); }
function gdToFloat(s) { var v=parseFloat(s); return isNaN(v)?0:v; }
function gdSpec(v,spec) {
    var m=/^([<>^-]?)(0?)(\d*)(?:\.(\d+))?([a-zA-Z])?$/.exec(spec);
    var out=String(v),pad,width=+m[3]||0,left=m[1]==="<" || m[1]==="-";
    if(m[5]==="d") out=String(gdInt(v));
    if(m[4]!==undefined) out=typeof v==="number"?v.toFixed(+m[4]):out.slice(0,+m[4]);
    if(m[5]==="x"||m[5]==="X") { out=(gdInt(v)>>>0).toString(16); if(m[5]==="X") out=out.toUpperCase(); }
    if(m[5]==="o") out=(gdInt(v)>>>0).toString(8);
    if(m[5]==="c") out=String.fromCharCode(v);
    if(m[5]==="e") out=Math.abs(v).toExponential(m[4]!==undefined?+m[4]:6);
    if(width>out.length) {
        pad=Array(width-out.length+1).join(" ");
        out=m[2]&&typeof v==="number"?(v<0?"-"+gdPad(out.slice(1),width-1):gdPad(out,width)):
            m[1]==="^"?pad.slice(0,(width-out.length)>>1)+out+pad.slice(0,width-out.length-((width-out.length)>>1)):
            left?out+pad:pad+out;
    }
    return out;
}
// "{}" posicional, "{nome}" por chave e "{{" literal, como String.format.
function gdFormat(s,values) {
    var next=0;
    return s.replace(/\{\{|\}\}|\{([^{}:]*)(?::([^{}]*))?\}/g,function(all,key,spec){
        if(all==="{{") return "{";
        if(all==="}}") return "}";
        // "{}" consome os valores em ordem; "{0}" e "{nome}" escolhem a chave.
        var k=key===""?next++:key;
        return gdSpec(Array.isArray(values)?values[+k]:values[k],spec||"");
    });
}
// str() do Godot para print e push_*: numeros, vetores, dicionarios e nos.
function gdStr(v) {
    if(typeof v==="number") return String(Math.round(v*1e6)/1e6);
    if(Array.isArray(v)) return "["+v.map(gdStr).join(", ")+"]";
    if(v===null || v===undefined) return "<null>";
    if(typeof v==="object") {
        if(typeof v.name==="string" && v.children) return v.name;
        var keys=Object.keys(v),i;
        for(i=0;i<keys.length;i++) keys[i]=keys[i]+": "+gdStr(v[keys[i]]);
        return "{"+keys.join(", ")+"}";
    }
    return String(v);
}
function gdText(args) {
    var i,out=[];
    for(i=0;i<args.length;i++) out.push(gdStr(args[i]));
    return out.join(" ");
}
// Metodo como Callable: uma unica funcao amarrada por objeto e nome, para
// disconnect e is_connected reconhecerem a mesma referencia.
function gdMethod(o,name) {
    var m=o.$methods || (o.$methods=Object.create(null));
    var f=m[name];
    if(!f) { f=o[name].bind(o); f.$base=o[name]; f.$owner=o; m[name]=f; }
    return f;
}
"""
OPS = {ast.Sub: "-", ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^",
       ast.LShift: "<<", ast.RShift: ">>", ast.Mod: "%", ast.Lt: "<", ast.Gt: ">",
       ast.LtE: "<=", ast.GtE: ">="}
CALLS = {"posmod": ("gdPosmod", 2), "str": ("String", 1), "int": ("gdInt", 1), "float": ("Number", 1),
         "mini": ("Math.min", 2), "maxi": ("Math.max", 2), "absi": ("Math.abs", 1),
         "floor": ("Math.floor", 1), "floorf": ("Math.floor", 1), "floori": ("Math.floor", 1),
         "ceil": ("Math.ceil", 1), "ceilf": ("Math.ceil", 1),
         "round": ("gdRound", 1), "roundf": ("gdRound", 1), "roundi": ("gdRound", 1),
         "pow": ("Math.pow", 2), "powf": ("Math.pow", 2), "fmod": ("gdFmod", 2), "fposmod": ("gdPosmod", 2),
         "wrapf": ("gdWrap", 3), "lerp": ("gdLerp", 3), "lerpf": ("gdLerp", 3),
         "remap": ("gdRemap", 5), "smoothstep": ("gdSmoothstep", 3),
         "snapped": ("gdSnapped", 2), "snappedf": ("gdSnapped", 2),
         "is_equal_approx": ("gdEqApprox", 2), "is_zero_approx": ("gdZeroApprox", 1),
         "randf_range": ("gdRandRange", 2), "randi": ("gdRandi", 0), "randomize": ("gdRandomize", 0),
         "char": ("String.fromCharCode", 1)}
SCALAR_CALLS = {"is_finite": ("isFinite",1), "absf": ("Math.abs",1), "sin": ("Math.sin",1), "cos": ("Math.cos",1),
                "atan2": ("Math.atan2",2), "sqrt": ("Math.sqrt",1), "ceili": ("Math.ceil",1),
                "minf": ("Math.min",2), "maxf": ("Math.max",2), "tan": ("Math.tan",1), "atan": ("Math.atan",1),
                "asin": ("Math.asin",1), "acos": ("Math.acos",1), "exp": ("Math.exp",1), "log": ("Math.log",1)}
SCALAR_OPS = {ast.Add:"+", ast.Mult:"*", ast.Div:"/", ast.Eq:"===", ast.NotEq:"!=="}
VECTORS = {"RIGHT": [1,0], "LEFT": [-1,0], "UP": [0,-1], "DOWN": [0,1], "ZERO": [0,0]}
# Metodos de String de um argumento; {a} e o texto e {b} o argumento.
STRINGS = {"begins_with": "gdBegins({a},{b})", "ends_with": "gdEnds({a},{b})", "contains": "gdHas({a},{b})",
           "replace": "gdReplace({a},{b})", "count": "gdCount({a},{b})", "to_int": "gdToInt({a})",
           "pad_zeros": "gdPad({a},{b})", "repeat": "gdRepeat({a},{b})", "trim_prefix": "gdTrimPrefix({a},{b})",
           "trim_suffix": "gdTrimSuffix({a},{b})", "join": "({b}).join({a})", "format": "gdFormat({a},{b})"}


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
                if f.id == "rad_to_deg" and len(args) == 1:
                    return "(" + args[0] + "*(180/Math.PI))"
                if f.id == "range":
                    return "gdRange(" + ",".join(args) + ")"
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
                if not args and f.attr in ("size","length","back","pop_front","pop_back","duplicate","clear","values","is_empty"):
                    return {"size":f"gdSize({a})", "length":a+".length", "back":a+"["+a+".length-1]",
                            "pop_front":a+".shift()", "pop_back":a+".pop()", "duplicate":a+".slice()",
                            "clear":f"gdClear({a})", "values":f"gdValues({a})", "is_empty":f"gdEmpty({a})"}[f.attr]
                if len(args) == 1 and f.attr == "duplicate":
                    return f"({e(node.args[0])}?JSON.parse(JSON.stringify({a})):{a}.slice())"
                if len(args) == 1 and f.attr == "has":
                    return f"gdHas({a},{args[0]})"
                if len(args) == 1 and f.attr == "push_front":
                    return f"{a}.unshift({args[0]})"
                if len(args) == 1 and f.attr in ("append","erase","find"):
                    b = args[0]
                    return {"append":f"{a}.push({b})", "erase":f"gdErase({a},{b})",
                            "find":f"gdFind({a},{b})", "replace":f"gdReplace({a},{b})"}[f.attr]
                if f.attr == "count" and len(args) == 1:
                    return f"gdCount({a},{args[0]})"
                if f.attr == "substr" and 1 <= len(args) <= 2:
                    return f"{a}.substr({','.join(args)})"
                if f.attr == "to_int" and not args:
                    return f"gdToInt({a})"
                if f.attr == "replace" and len(args) == 2:
                    return f"gdReplace({a},{args[0]},{args[1]})"
                if len(args) == 1 and f.attr in STRINGS:
                    return STRINGS[f.attr].format(a=a, b=args[0])
                if f.attr == "find" and len(args) == 2:
                    return f"{a}.indexOf({args[0]},{args[1]})"
                if f.attr == "rfind" and 1 <= len(args) <= 2:
                    return f"{a}.lastIndexOf({','.join(args)})"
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
                if isinstance(case.pattern, ast.MatchAs) and case.pattern.pattern is None and not case.guard:
                    # O `_` do GDScript e o ramo final, sem teste.
                    blocks.append(self.block(case.body))
                    break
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
            return (f"for(var {i}=0,{i}s=gdIter({e(it)});{i}<{i}s.length;{i}++){{{x}={i}s[{i}];"
                    + self.block(node.body) + "}")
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
