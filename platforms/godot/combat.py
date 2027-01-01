"""Compile VaelGo's authored LimboAI HSM and its separate damage event tree."""

from .biome import number
from .gameplay import color, slot_of

STATES = "idle flee chase windup charge recover stagger ritual burrow rage dead".split()
RITES = "witch briar fang jaws mire tether anvil quake howl hunt bell steps rime thaw".split()


def ticks(seconds):
    """Reproduce the first <= 0 comparison of a GDScript float at 30 Hz.
    A duration exactly on the boundary can expire one tick after ceil(t*30).
    Only the export host needs double precision.
    """
    if not 0 <= seconds <= 3600:
        raise ValueError("Duração de combate fora do intervalo")
    n = 0
    while seconds > 0:
        seconds -= 1.0 / 30
        n += 1
    return str(n)


def nums(*values):
    return ",".join(map(number, values))


def boolean(value):
    return "true" if value else "false"


def tag(value, choices):
    if value not in choices:
        raise ValueError("Valor desconhecido em CreatureAI: " + str(value))
    return "vael::" + value.capitalize()


def spell(row):
    def zones(key, limit):
        if len(row[key]) > limit:
            raise ValueError("Limite de zonas de ritual excedido")
        return "{" + ",".join("{" + nums(*zone) + "}" for zone in row[key]) + "}"

    fields = "windup reach mult cue hold_time break_distance goal_radius step_interval step_margin heal venom frost"
    return (
        "{"
        + tag(row["id"], RITES)
        + ","
        + nums(*(row[k] for k in fields.split()))
        + f",{ticks(row['windup'])},{len(row['danger'])},{len(row['goals'])},"
        + zones("danger", 3)
        + ","
        + zones("goals", 2)
        + "}"
    )


def strike(kind, row):
    name = {
        "charge": "rush",
        "caster": "caster",
        "special": "special",
        "ranged": "ranged",
        "emerge": "emerge",
        "hit": "hit",
    }[kind]
    target = kind in ("caster", "ranged", "emerge") or row.get("at") == "player"
    return (
        "{vael::"
        + name.capitalize()
        + ","
        + ticks(row["windup"])
        + ","
        + nums(
            row.get("mult", 1),
            row.get("radius", 0),
            row.get("inner", 0),
            row.get("width", 1.5),
            row.get("speed", 0),
            row.get("venom", 0),
            row.get("frost", 0),
        )
        + ","
        + ticks(row.get("recover", 0))
        + ","
        + boolean(target)
        + "}"
    )


class Tree:
    """The installed enemies use synchronous leaves. State duration lives in the HSM.
    Fold constant species checks before emission, preserving short-circuit effects."""

    def __init__(self, entry, enemies):
        self.entry = entry
        self.enemies = enemies
        self.d = entry["stats"]
        self.kind = entry["kind"]
        self.phases = self.d.get("phases", [])
        if set(entry["states"]) != set(STATES) or len(self.phases) > 2:
            raise ValueError(entry["path"] + ": confira os estados ou fases de CreatureAI")

    def stats(self):
        d = self.d
        shield = d.get("shield", {})
        return (
            "{"
            + nums(
                d["hp"],
                d["chase"],
                d["wander"],
                d["aggro"],
                d["deaggro"],
                d["deaggro"] * self.entry["leash"],
                d["range"],
                d["damage"],
            )
            + ","
            + ticks(d["recover"])
            + ","
            + nums(
                d["poise"],
                d.get("enrage", 0),
                d["radius"],
                d["body"],
                d["height"],
                shield.get("arc", 2),
                shield.get("reduce", 0),
            )
            + ","
            + boolean(d.get("nocturnal"))
            + ","
            + boolean(self.entry["night"])
            + ","
            + str(int(self.entry["index"]))
            + "}"
        )

    def trait(self, key, emit):
        value = emit(self.d[key]) if key in self.d else "false"
        for index, phase in enumerate(self.phases):
            if key in phase:
                value = f"(a.phase=={index}?{emit(phase[key])}:{value})"
        return value

    def attack(self, kind, row):
        move = strike(kind, row)
        cooldown = self.d["cooldown"]
        wait = ticks(cooldown + row["windup"])
        angry = ticks(cooldown / 1.2 + row["windup"])
        if kind in ("ranged", "caster"):
            return f"(a.gap>={number(row['min'])} && a.gap<={number(row['range'])} && t.prepare({move},{ticks(row['cooldown'] + row['windup'])}))"
        if kind == "charge":
            if row["speed"] <= 0:
                raise ValueError("Investida com velocidade inválida")
            return (
                f"(a.specialWait<=0 && a.gap>={number(row['min'])} && a.gap<={number(row['max'])}"
                f" && a.hp<=d.hp*{number(row.get('below', 1))} && ((a.specialWait={number(row['cooldown'])}),t.prepare({move},{wait})))"
            )
        gate = f" && (a.count+1)%{max(1, int(row['every']))}==0" if kind == "special" else ""
        reach = number(row.get("reach", self.d["range"]))
        return f"(a.gap<={reach}{gate} && t.prepare({move},a.fury>1?{angry}:{wait}))"

    def expression(self, n):
        k = n["type"]

        def args(names):
            return nums(*(n[name] for name in names.split()))

        if k in ("BTSequence", "BTSelector", "BTDynamicSelector"):
            sequence = k == "BTSequence"
            identity = boolean(sequence)
            terms = []
            for child in n["children"]:
                expr = self.expression(child)
                if expr != identity:
                    terms.append(expr)
                if expr == boolean(not sequence):
                    break
            return "(" + (" && " if sequence else " || ").join(terms) + ")" if terms else identity
        if k == "BTAlwaysSucceed" and len(n["children"]) == 1:
            return "((void)" + self.expression(n["children"][0]) + ",true)"
        if k == "BTCheckVar":
            var = n["key"]
            if var in ("wild", "escaping") and n["op"] == 0:
                return boolean(not n["value"])
            if var == "gone" and n["op"] == 0:
                return "hero.gone" if n["value"] else "!hero.gone"
            if var == "rite_result" and n["op"] == 0:
                return "(a.result==" + tag(n["value"], ("broken", "done")) + ")"
            if var in ("wait", "clock") and n["op"] == 2:
                return f"(a.{var}<={number(n['value'])})"
        if k == "species":
            return boolean(self.kind in n["kinds"])
        # Creature.actor has no Noetic controller. These branches all fail
        # in the original leaves when there is no intent, pack or scare.
        if k in ("bolt", "follow_intent", "investigate_lantern", "retreat", "keep_formation"):
            return "false"
        if k == "notice_hero":
            return "t.notice(" + args("height daylight stealth") + ")"
        if k == "raise_alarm":
            return "t.change(vael::Chase)"
        if k == "wander":
            route = tag(n["route"], ("wander", "perimeter", "line", "watch", "nocturnal"))
            return f"t.patrol({route},{args('min_seconds max_seconds arrival radius_scale')},{max(3, int(n['corners']))})"
        if k == "pursue":
            return "t.pursue()"
        if k == "disengage":
            return "t.disengage(" + ticks(n["return_seconds"]) + "," + args("calm_seconds") + ")"
        if k == "level_with_hero":
            return "(size(a.to.y)<=" + args("max_height") + ")"
        if k == "attack_turn":
            return "t.turn()"
        if k == "attack":
            kind = n["attack"]
            if kind == "hit":
                return self.attack(kind, self.d)
            return self.trait(kind, lambda row: self.attack(kind, row))
        if k == "signature":
            row = dict(n, mult=n["damage_scale"], at="player" if n["at_target"] else "")
            return self.attack("special", row)
        if k == "maneuver":
            style = tag(
                "escape" if n["style"] == "flee" else n["style"],
                ("escape", "close", "back", "circle", "brace", "intercept", "weave", "screen", "surge"),
            )
            allies = [i for i, e in enumerate(self.enemies) if e["kind"] == n["protect"]]
            ally = "nullptr"
            for i in allies:
                ally = f"nearer(a,{ally},&vars.foe[{i}])"
            return f"t.maneuver({style},{args('near far speed advance period min_wait below_health burst rest')},{ally})"
        if k == "hold_distance":
            return "(a.gap<=d.range*" + args("reach_fraction") + " && ((a.pace=0),true))"
        if k == "windup":
            return (
                "([&](){ if (a.clock*vael::dt>"
                + args("lock_seconds")
                + " && a.move.id!=vael::Emerge) a.look=a.to; return true; }())"
            )
        if k == "charge":
            return "t.charge()"
        if k == "state_check":
            return {
                "wall": "a.wall",
                "prey": "false",
                "safe": "(hero.gone || a.gap>d.aggro*" + args("safe_distance") + ")",
            }[n["check"]]
        if k == "resume":
            return (
                "t.change("
                + tag(n["destination"], STATES)
                + ","
                + ticks(n["seconds"])
                + ","
                + boolean(n["reset_home"])
                + ")"
            )
        if k == "resolve":
            effect = n["effect"]
            if effect == "impact":
                return "t.impact()"
            if effect == "brake":
                return "t.change(vael::Recover,a.move.recovery?a.move.recovery:" + ticks(n["recovery"]) + ")"
            if effect == "emerge":
                return self.trait(
                    "burrow",
                    lambda row: "t.emerge(" + strike("emerge", row) + "," + ticks(n["recovery"]) + ")",
                )
            if effect == "channel":
                return "t.channel(rites[a.second])" if self.entry["rites"] else "false"
            if effect == "break_spell":
                return (
                    "([&](){ t.change(vael::Recover,"
                    + ticks(0.9)
                    + "); receive(d.hp*"
                    + args("backlash")
                    + ",0.f); "
                    "if(a.state!=vael::Dead && a.state!=vael::Rage) t.stagger("
                    + ticks(n["opening"])
                    + "); return true; }())"
                )
        if k == "boss_turn":
            return "((a.riteWait-=vael::dt),(a.trickWait-=vael::dt),true)" if self.d.get("boss") else "false"
        if k == "boss_power":
            if n["power"] == "ritual":
                return (
                    "t.ritual(rites[a.nextRite]," + args("ritual_interval enraged_interval") + ")"
                    if self.entry["rites"]
                    else "false"
                )
            if n["power"] == "blink":
                return self.trait("blink", lambda row: "t.blink(" + nums(row["every"], row["dist"]) + ")")
            if n["power"] == "burrow":
                return self.trait(
                    "burrow",
                    lambda row: (
                        "t.dive(" + number(row["every"] + row["under"]) + "," + ticks(row["under"]) + ")"
                    ),
                )
        if k == "boss_phase":
            if self.kind != n["kind"] or not self.phases:
                return "false"
            return f"t.phase({len(self.phases) - 1},{args('first second')},{ticks(n['roar'])},{args('trick_delay')})"
        if k == "on_hit":
            threshold = "boss_limit" if self.d.get("boss") else "posture_limit"
            return {
                "revenge": "false",
                "wake": "(a.state==vael::Idle && t.change(vael::Chase))",
                "accumulate": "((a.posture+=stance),(a.flinch+=damage),true)",
                "balance": "(a.posture>=" + args(threshold) + " && t.stagger(" + ticks(n["duration"]) + "))",
                "flinch": "(a.state!=vael::Charge && a.state!=vael::Ritual && a.flinch>=d.hp*d.poise && "
                "((a.flinch=0),a.state==vael::Stagger || t.change(vael::Stagger,"
                + ticks(n["duration"])
                + ")))",
            }[n["response"]]
        raise ValueError(self.entry["path"] + ": tarefa LimboAI não reconhecida " + str(n)[:90])

    def code(self, i, slot, x, y, terrain):
        e = self.entry
        rites = e["rites"]
        out = [
            "{",
            f"auto& a=vars.foe[{i}]; auto& obj=s.object[{slot}];",
            f"static constexpr vael::Stats d={self.stats()};",
            f"vael::Tick t{{a,hero,d,{i},vars.tick30*vael::dt}};",
        ]
        if rites:
            out.append(
                "static constexpr vael::Rite rites[2]={"
                + ",".join(spell(r) for r in (rites[0], rites[-1]))
                + "};"
            )
        out.extend(
            [
                "if (a.state!=vael::Dead) {",
                "const float previousHp=a.hp; const auto previousState=a.state;",
                "auto receive=[&](float damage,float stance) {",
                "if (a.hidden() || a.state==vael::Rage) return;",
                "if (a.state==vael::Stagger) damage*=1.5f;",
                "a.hp=max(0.f,a.hp-damage); if (a.hp==0) {t.change(vael::Dead);return;}",
                "(void)" + self.expression(e["hit"]) + "; };",
                f"if (victim=={i}) {{",
                "float damage=heroDamage;",
                "if ((a.state==vael::Chase || a.state==vael::Idle) && GDVector{sine(a.heading),0,cosine(a.heading)}.dot((hero.at-a.at).normalized())>d.shieldArc) damage*=1.f-d.reduce;",
            ]
        )
        if rites:
            out.append(
                "if (a.state==vael::Ritual && rites[a.second].id==vael::Mire && heroStance>=50) a.lit=1;"
            )
        out.extend(["receive(damage,heroStance); }", "t.begin(); switch(a.state) {"])
        for state, node in e["states"].items():
            if state != "dead":
                out.append(f"case {tag(state, STATES)}: (void){self.expression(node)}; break;")
        out.extend(
            [
                "default: break; }",
                "if (a.state!=vael::Dead) {",
                "if (a.look.length_squared()>.000001f || a.steer.length_squared()>.000001f) {",
                "int angle=vael::bearing(a.look.length_squared()>.000001f?a.look:a.steer);",
                "a.heading=int16_t(a.heading+clamp(int(int16_t(angle-a.heading)),-4096,4096)); }",
                "obj.yaw=a.heading;",
                "a.at=a.at+vael::flat(a.steer).normalized()*(a.pace*vael::dt);",
                "Vec pos=a.at.world(); float x=pos.x,y=pos.y;",
                "slideCircle(s,d.body,pos.x,pos.y); a.wall=pos.x!=x || pos.y!=y;",
                "if (!terrain.place(pos)) a.wall=true;" if terrain else "",
                "obj.pos=pos; a.at=gdPosition(pos);",
                "obj.pitch=a.state==vael::Stagger?1700:a.state==vael::Windup?-750:0;",
                "}",
                f"setVisible({slot},a.state!=vael::Dead && !a.hidden());",
                "if (previousHp!=a.hp || previousState!=a.state || a.state==vael::Windup || a.state==vael::Ritual)",
                f"GDOverlay<State>::invalidate(s,{x + 10},{y + 31},{x + 260},{y + 47});",
                "} }",
            ]
        )
        return out


def compile_enemies(program, data, objects, actor, text, init, inputs):
    entries = data.get("enemies", [])
    count = len(entries)
    if count > 8:
        raise ValueError("Limite de oito agentes CreatureAI por recorte")
    config = data.get("hero", {})
    custom = bool(config)
    hero = slot_of(objects, config["path"]) if custom else actor
    if hero < 0:
        raise ValueError("CreatureAI requer CharacterBody3D ou malha c3d_hero")
    if objects[hero].get("motion", {}).get("role") == "hero":
        objects[hero]["motion"]["controlled"] = True
    program.tap = program.input_used = True
    program.fields.append("vael::Player hero;")
    if count:
        program.fields.append(f"vael::Foe foe[{count}];")
    if program.terrain and custom:
        init.append(f"terrain.place(s.object[{hero}].pos);")
    if any(config.get(key, 1) <= 0 for key in ("hp", "speed", "damage", "stance", "reach")):
        raise ValueError("Atributos de c3d_hero devem ser positivos")
    hp = number(config.get("hp", 100))
    speed = number(config.get("speed", 4.5))
    damage = number(config.get("damage", 20))
    stance = number(config.get("stance", 38))
    reach = number(config.get("reach", 2.3))
    init.append(
        f"vars.hero={{}}; vars.hero.hp={hp}; vars.hero.turn=-1; vars.hero.at=gdPosition(s.object[{hero}].pos);"
    )
    inputs.append(
        ("if (!vars.page) " if program.dialogue else "")
        + "{ if (ms>=0) vars.hero.control((ms>>21)&31); if (actionTap) { vars.hero.strike=true; actionTap=false; } }"
    )
    guard = "if(!vars.page)" if program.dialogue else ""
    steps = [
        guard + " {",
        "auto& hero=vars.hero; const float playerHp=hero.hp;",
        f"auto& body=s.object[{hero}];",
        "hero.reload=max(0.f,hero.reload-vael::dt); hero.guard=max(0.f,hero.guard-vael::dt);",
        "hero.frost=max(0.f,hero.frost-vael::dt); hero.venom=max(0.f,hero.venom-vael::dt);",
        "if (hero.venom>0) hero.hp=max(0.f,hero.hp-2.f*vael::dt);",
        "hero.gone=hero.hp<=0; hero.act();",
    ]
    if custom:
        steps.extend(
            [
                f"hero.velocity=GDVector{{axisX,0,axisZ}}*(hero.gone?0.f:{speed}*(hero.frost>0?.5f:1.f)*(hero.dodge?1.7f:hero.crouched?.5f:1.f));",
                "body.pos=body.pos+hero.velocity.world()*vael::dt;",
                ""
                if objects[hero].get("clips")
                else "body.pitch=hero.dodge?hero.roll*8192:hero.crouched?4800:hero.airborne?-1800:0;",
                "slideCircle(s,.32f,body.pos.x,body.pos.y);",
                "terrain.place(body.pos);" if program.terrain else "",
                "hero.velocity=vael::flat(gdPosition(body.pos)-hero.at)*30.f;" if program.terrain else "",
                "if (hero.velocity.length_squared()>.001f) body.yaw=vael::bearing(hero.velocity)-32768;",
            ]
        )
    else:
        steps.append("hero.velocity=(gdPosition(body.pos)-hero.at)*30.f;")
    steps.append("hero.at=gdPosition(body.pos);")
    if not count:
        steps.extend([
            "if (hero.strike && !hero.gone && hero.reload<=0) {",
            "hero.heavySwing=hero.heavy; hero.reload=hero.heavy?.68f:.35f; }",
            "hero.strike=false;",
        ])
    else:
        steps.extend(
            [
                f"const float heroDamage={damage}*(hero.heavy?1.5f:1.f),heroStance={stance}*(hero.heavy?2.f:1.f);",
                "int victim=-1;",
                "if (hero.strike && !hero.gone && hero.reload<=0) {",
                f"float best={reach}; int next=0;",
                "for (const auto& f:vars.foe) { float gap=f.at.distance_to(hero.at);",
                "if (f.state!=vael::Dead && !f.hidden() && f.state!=vael::Rage && gap<=best) { best=gap; victim=next; } ++next; }",
                "if(victim>=0) { hero.heavySwing=hero.heavy; hero.reload=hero.heavy?.68f:.35f;",
            ]
        )
        if custom:
            steps.append("body.yaw=vael::bearing(vars.foe[victim].at-hero.at)-32768;")
        steps.extend(
            [
                "} } hero.strike=false;",
                "[[maybe_unused]] auto nearer=[](const vael::Foe& a,const vael::Foe* last,const vael::Foe* b){",
                "if (b->state==vael::Idle || b->state==vael::Dead) return last;",
                "return last && a.at.distance_to(last->at)<a.at.distance_to(b->at)?last:b; };",
            ]
        )
    overlay = ["{ const auto& player=vars.hero;"]
    for i, e in enumerate(entries):
        overlay.append(f"vael::warnings(hud,vars.foe[{i}],player,{number(e['stats']['range'])});")
    if program.dialogue:
        overlay.append("if (!vars.page) {")
    for index, label in enumerate(["Defesa", "Esquiva", "Pulo", "Agachar", "Pesado"]):
        x = 174 + 136 * index
        overlay.extend(
            [
                f"if (hud.touched({x},528,{x + 130},584)) {{",
                f"gdBox(screen,{x},528,{x + 130},584,(player.held & {1 << index})?{color(0x286558)}:{color(0x11222B)});",
                text.line(label, x + 65 - text.width(label) // 2, 542, 0xFFF6DF),
                "}",
            ]
        )
    if program.dialogue:
        overlay.append("}")
    overlay.extend(
        [
            f"if (hud.touched(26,22,296,68)) {{ gdBox(screen,26,22,296,68,{color(0x11222B)});",
            text.line("Vida", 38, 31, 0xE9E4D7),
            f"gdBox(screen,106,39,106+int(176.f*player.hp/{hp}),51,{color(0x69D9BB)}); }}",
        ]
    )
    for i, e in enumerate(entries):
        slot = slot_of(objects, e["path"])
        tree = Tree(e, entries)
        if objects[slot].get("motion", {}).get("role") == "enemy":
            objects[slot]["motion"]["foe"] = i
        if program.terrain:
            init.append(f"terrain.place(s.object[{slot}].pos);")
        init.append(
            f"vars.foe[{i}].spawn(gdPosition(s.object[{slot}].pos),{tag(e['initial'], STATES)},{number(e['stats']['hp'])},{ticks(e['wait'])},{number(e['special_wait'])},{i + 1}u);"
        )
        if e["rites"]:
            init.append(f"vars.foe[{i}].riteWait={number(e['rite_wait'])};")
            overlay.append(f"if (vars.foe[{i}].state==vael::Ritual) {{ const auto& cast=vars.foe[{i}];")
            for j, spell_data in enumerate(e["rites"]):
                if len(e["rites"]) == 2:
                    overlay.append("if (cast.second==" + boolean(j) + ") {")
                hint = spell_data["hint"]
                if text.width(hint) > 940:
                    hint = hint.split(" · ")[-1]
                while text.width(hint) > 940:
                    hint = hint[:-1]
                cue = spell_data["cue_text"]
                if text.width(cue) > 940:
                    raise ValueError("Aviso do ritual longo demais")
                overlay.extend(
                    [
                        "hud.mark(32,474,992,518);",
                        f"gdBox(screen,32,474,992,518,{color(0x11222B)});",
                        f"if (cast.remaining<={number(spell_data['cue'])} && {boolean(bool(cue))}) {{",
                        text.line(cue, 512 - text.width(cue) // 2, 482, 0xFFC757),
                        "} else {",
                        text.line(hint, 512 - text.width(hint) // 2, 482, 0xFFF6DF),
                        "}",
                    ]
                )
                if len(e["rites"]) == 2:
                    overlay.append("}")
            overlay.append("}")
        x, y = 728 - 292 * (i % 2), 22 + 56 * (i // 2)
        steps.extend(tree.code(i, slot, x, y, program.terrain))
        title = e["stats"]["title"]
        while text.width(title) > 244:
            title = title[:-1]
        overlay.extend(
            [
                f"if (hud.touched({x},{y},{x + 270},{y + 52})) {{ const auto& f=vars.foe[{i}];",
                f"gdBox(screen,{x},{y},{x + 270},{y + 52},{color(0x11222B)});",
                text.line(title, x + 10, y + 2, 0xFFF6DF),
                f"gdBox(screen,{x + 10},{y + 31},{x + 10}+int(250.f*f.hp/{number(e['stats']['hp'])}),{y + 38},{color(0xE76A51)});",
                "if(f.state==vael::Windup || f.state==vael::Charge || f.state==vael::Ritual) {",
                "float progress=f.state==vael::Ritual?1.f-f.remaining/c3d::max(.001f,f.windup):f.state==vael::Windup?1.f-float(f.clock)/c3d::max(1,f.move.windup):1.f; progress=c3d::clamp(progress,0.f,1.f);",
                f"gdBox(screen,{x + 10},{y + 41},{x + 10}+int(250.f*progress),{y + 47},{color(0xFFC757)}); }} }}",
            ]
        )
    overlay.append("}")
    program.draw[:0] = overlay
    steps.extend(["if (playerHp!=hero.hp) GDOverlay<State>::invalidate(s,106,39,282,51);", "}"])
    inputs.insert(
        0, "if (ms>=0 && vars.hero.held!=((ms>>21)&31)) GDOverlay<State>::invalidate(s,174,528,854,584);"
    )
    if program.dialogue:
        # The lowest response can overlap a combat button. B also means both
        # close and guard. Route these using the page at the start of the tick.
        inputs.insert(0, "if (ms>=0) { if (vars.page) ms&=~(31<<21); "
                         "else if ((ms&(1<<26)) || ((ms>>18)&7)==7) actionTap=false; }")
    program.fixed_steps.extend(steps)
