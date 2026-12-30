"""Resolver conexoes persistentes do editor antes de gerar as chamadas CLRN."""
from dataclasses import dataclass, field


@dataclass
class Signal:
    params: list
    listeners: list = field(default_factory=list)

    def dispatch(self, *args):
        return " ".join(f"{symbol}({', '.join(args)});" for symbol in self.listeners)


class Events:
    def __init__(self, data):
        self.timers = {t["path"]: t for t in data.get("timers", [])}
        self.areas = {a["path"]: a for a in data.get("areas", [])}
        self.hud = {h["path"]: (i, h) for i, h in enumerate(data.get("hud", []))}
        self.audio = {a["path"]: i for i, a in enumerate(data.get("audio", []))}
        self.destinations = data.get("destinations", {})
        self.input_used = False
        self.tap = False
        self.singletons = {}
        self.actions = data.get("actions", {})
        self.links = data.get("links", [])
        self.timer_names = {path: f"vars.timer{i}" for i, path in enumerate(self.timers)}
        self.signals = {}
        for path in self.timers:
            self.signals[path, "timeout"] = Signal([])
        for path in self.areas:
            for name in ("body_entered", "body_exited"):
                self.signals[path, name] = Signal(["Node3D"])

    def bind(self, scripts, paths):
        for link in self.links:
            source, name = link["source"], link["signal"]
            target = scripts.get(paths.get(link["target"]))
            method = link["method"]
            origin = f"{source}.{name} -> {link['target']}.{method}"
            signal = self.signals.get((source, name))
            if not signal or not target or method not in target.methods:
                raise ValueError(origin + ": sinal ou metodo indisponivel")
            symbol, params, ret, _ = target.methods[method]
            if params != signal.params or ret != "void" or method in ("_ready", "_physics_process", "_process"):
                raise ValueError(origin + ": assinatura de sinal incompativel")
            signal.listeners.append(symbol)

    def generate(self, objects, fields, init, number, literal):
        steps = []
        if self.areas:
            actors = [(i, o) for i, o in enumerate(objects) if "radius" in o]
            if not actors:
                raise ValueError("Area3D requer um personagem")
            for i, (path, area) in enumerate(self.areas.items()):
                if not area["enabled"]:
                    continue
                center = literal(area["center"]).as_type("Vector3")
                half = literal(area.get("half", [0, 0, 0])).as_type("Vector3")
                for slot, actor in actors:
                    if "slots" in area and slot not in area["slots"]:
                        continue
                    radius = actor["radius"]
                    stem = max(0, actor.get("height", 2 * radius) * 0.5 - radius)
                    enter = self.signals[path, "body_entered"].dispatch(str(slot))
                    leave = self.signals[path, "body_exited"].dispatch(str(slot))
                    distance = number(radius + area.get("radius", 0))
                    name = f"inside{i}_{slot}"
                    fields.append(f"bool {name};")
                    init.append(f"vars.{name} = false;")
                    steps.append(f"""{{ const bool hit = gdOverlap(s.object[{slot}].pos, {center}, {half}, {number(stem)}, {distance});
if (hit != vars.{name}) {{
    vars.{name} = hit;
    if (hit) {{ {enter} }} else {{ {leave} }}
}} }}""")
        for i, (path, timer) in enumerate(self.timers.items()):
            symbol = self.timer_names[path]
            fields.append(f"GDTimer timer{i};")
            init.append(f"{symbol} = {{{number(timer['wait'])}, 0, false}};")
            if timer["auto"]:
                init.append(f"{symbol}.start();")
            timeout = self.signals[path, "timeout"].dispatch()
            once = "true" if timer["once"] else "false"
            steps.append(f"if ({symbol}.tick(dt, {once})) {{ {timeout} }}")
        return steps
