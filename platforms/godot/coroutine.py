"""Baixa métodos GDScript com await para estados ES5 por invocação."""

import ast


class Coroutine:
    def __init__(self, compiler):
        self.compiler = compiler
        self.states = ["return finish(null);"]
        self.temps = []

    def state(self, code):
        self.states.append(code)
        return len(self.states) - 1

    def emit(self, body):
        first = self.sequence(body, 0)
        temps = "," + ",".join(self.temps) if self.temps else ""
        cases = "\n".join(f"case {i}: {code}" for i, code in enumerate(self.states))
        return (
            f"var pc={first}{temps};\n"
            "return coroutine(m,function(resume,finish,value){\n"
            "while(true){switch(pc){\n" + cases + "\n}}});}"
        )

    def sequence(self, body, after, stop=None, again=None):
        # Construção de trás para frente. Cada desvio conserva o destino
        # mesmo se a continuação acordar muitos frames depois.
        e = self.compiler.expr
        for node in reversed(body):
            jump = f"pc={after};continue;"
            if isinstance(node, (ast.Assign, ast.Expr, ast.Return)) and isinstance(node.value, ast.Await):
                if isinstance(node, ast.Assign):
                    if len(node.targets) != 1:
                        raise ValueError("Use um destino por await")
                    after = self.state(e(node.targets[0]) + "=value;" + jump)
                if isinstance(node, ast.Return):
                    after = self.state("return finish(value);")
                after = self.state(f"pc={after};return resume({e(node.value.value)});")
            elif isinstance(node, ast.Return):
                after = self.state("return finish(" + (e(node.value) if node.value else "null") + ");")
            elif isinstance(node, ast.If):
                yes = self.sequence(node.body, after, stop, again)
                no = self.sequence(node.orelse, after, stop, again)
                after = self.state(f"pc=({e(node.test)})?{yes}:{no};continue;")
            elif isinstance(node, ast.While) and not node.orelse:
                test = self.state("")
                enter = self.sequence(node.body, test, after, test)
                self.states[test] = f"pc=({e(node.test)})?{enter}:{after};continue;"
                after = test
            elif isinstance(node, ast.For) and not node.orelse and isinstance(node.target, ast.Name):
                test = self.state("")
                enter = self.sequence(node.body, test, after, test)
                arr, idx = f"a{test}", f"i{test}"
                self.temps.extend([arr, idx])
                it = node.iter
                if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range":
                    if len(it.args) not in (1, 2):
                        raise ValueError("Use range(limite) ou range(início, limite)")
                    start = e(it.args[0]) if len(it.args) == 2 else "0"
                    init = f"{idx}={start};{arr}={e(it.args[-1])};"
                    limit, item = arr, idx
                else:
                    init = f"{idx}=0;{arr}={e(it)};"
                    limit = f"lengthOf({arr})"
                    item = f"typeof {arr}==='number'?{idx}:{arr}[{idx}]"
                self.states[test] = (
                    f"if({idx}>={limit}){{{jump}}}{e(node.target)}={item};{idx}++;pc={enter};continue;"
                )
                after = self.state(init + f"pc={test};continue;")
            elif isinstance(node, ast.Break) and stop is not None:
                after = stop
            elif isinstance(node, ast.Continue) and again is not None:
                after = again
            else:
                if isinstance(node, ast.Match):
                    raise ValueError("match em corrotina ainda sem suporte")
                after = self.state(self.compiler.statement(node) + jump)
        return after
