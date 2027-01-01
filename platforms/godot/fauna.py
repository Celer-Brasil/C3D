"""Compile the Noetic definition returned by FaunaKernel into immutable tables."""

import math
from pathlib import Path
import shutil

from .biome import number


def record(*fields):
    return "{" + ",".join(map(str, fields)) + "}"


def floats(*values):
    return ",".join(map(number, values))


def point(pair):
    return "{" + floats(*pair) + "}"


def enum(value, allowed, prefix="wild::"):
    if value not in allowed.split():
        raise ValueError(f"Operação de fauna fora do perfil S31: {value!r}")
    return prefix + value


def kind(action):
    return next(iter(action.items())) if isinstance(action, dict) else (action, None)


def wide(pair):
    lo, hi = pair
    if not all(isinstance(i, int) and 0 <= i < 2**32 for i in pair):
        raise ValueError("Estado do gerador de fauna inválido")
    return str(lo | (hi << 32)) + "ull"


def prepare(levels, directory):
    motions = [
        obj["motion"]
        for level in levels
        for obj in level.get("objects", [])
        if obj.get("motion", {}).get("kind") == "fauna"
    ]
    if not motions:
        return ""
    header = Path(motions[0]["header"])
    if not header.is_file() or header.name != "noetic.h":
        raise ValueError("Reinstale godot-fauna com noetic.h")
    shutil.copyfile(header, directory / "noetic.h")
    shutil.copyfile(Path(__file__).with_suffix(".h"), directory / "fauna.h")
    return '#ifdef C3D_DECLARE_STATE\n#include "fauna.h"\n#endif\n'


SITES = "Away Food Water Burrow Bush Tree Cover Mud Home Rival MarkSpot Carcass"
ACTIONS = "GoTo Wander Rest Sniff Watch Groom Mark Eat Drink Dig Fight Teach"
CHECKS = {
    "": "Always",
    "water_near": "Water",
    "pasture_near": "Food",
    "shelter_near": "Shelter",
    "carcass_near": "Carcass",
    "injured": "Injured",
    "sentinel_duty": "Sentinel",
    "prey_near": "Prey",
    "pack_hunting": "Pack",
}
FACTORS = "Hunger Thirst Fatigue Fear Boredom Calm Safety Curiosity Mark Fight"


def site(dest, shelter):
    return enum(shelter if dest == "Shelter" else dest, SITES)


def names(sp):
    options = sp["brain"]["choose"]["options"]
    return list(options) + sorted(set(sp["activities"]) - set(options))


def definitions(sp, ids, actions, steps, nodes, edges):
    choose = sp["brain"]["choose"]
    shelter = sp["shelter"]
    acts = names(sp)
    threat = sp["brain"]["threat"]
    reactions = [""] + sorted(threat["reactions"])
    if len(acts) > 16 or len(reactions) > 9:
        raise ValueError(f"{sp['species']}: limite de 16 atividades e 8 reações")
    start, first = len(actions), len(nodes)
    for name in acts:
        activity = sp["activities"][name]
        spec = activity["steps"]
        test = choose.get("when", {}).get(name, "")
        if test not in CHECKS or not 1 <= len(spec) <= 255:
            raise ValueError(f"{name}: condição ou sequência Noetic não suportada")
        actions.append(
            record(
                len(steps),
                len(spec),
                sorted(acts).index(name),
                "wild::" + CHECKS[test],
                enum(activity["need"], FACTORS, "fauna::Factor::"),
                enum(
                    activity["curve"],
                    "Linear Step Accelerating FastStart",
                    "fauna::Factor::",
                ),
                number(activity.get("weight", 1)),
            )
        )
        for item in spec:
            op, dest = kind(item["do"])
            if dest == "Food" and name == "feast":
                dest = "Carcass"
            steps.append(
                record(
                    enum(op, ACTIONS),
                    site(dest or "Away", shelter),
                    floats(*item["secs"]),
                )
            )
    for name in reactions:
        node = (
            threat["reactions"][name]
            if name
            else {"do": "Freeze", "next": threat["first"]}
        )
        op, data = kind(node["do"])
        mode = data if op == "Alarm" else op
        params = data if isinstance(data, dict) else {}
        nodes.append(
            record(
                len(edges),
                len(node["next"]),
                enum(mode, "Freeze Flee Hide Thump TailFlag"),
                site(params.get("to", "Away"), shelter),
                number(params.get("secs", 1)),
            )
        )
        for dest, weight in node["next"]:
            edges.append(record(reactions.index(dest), number(weight)))
    rates, senses, motion = sp["needs"], sp["senses"], sp["locomotion"]
    marks, health, diet, learning = (
        sp.get(k, {}) for k in ("scent_marks", "health", "diet", "learning")
    )
    prey = sum(1 << ids[k] for k in set(diet.get("prey", [])) if k in ids)

    def index(name):
        return acts.index(name) if name in acts else -1

    return record(
        start,
        first,
        len(choose["options"]),
        index("shelter"),
        index("hunt"),
        index("feast"),
        index("fight"),
        site(shelter, shelter),
        enum(sp["routine"], "Crepuscular Nocturnal Diurnal MorningAfternoon"),
        int(bool(motion.get("hop"))),
        int("predator" in sp.get("sensors", [])),
        int(
            isinstance(sp["group"], dict) and sp["group"]["Group"].get("leader", False)
        ),
        int(bool(marks.get("enabled") and marks.get("kinds"))),
        int("Safe" in marks.get("meaning", [])),
        str(prey) + "u",
        floats(
            choose.get("noise", 0),
            rates["hunger_per_h"],
            rates["thirst_per_h"],
            rates["fatigue_per_h"],
            rates.get("fear_threshold", 60),
            marks.get("every_min", 0),
            marks.get("lasts_h", 24),
            senses["vision"],
            math.cos(senses["angle"] * 0.00872664626),
            senses["hearing"],
            senses["smell"],
            senses["night_vision"],
            motion["speed"],
            motion["flee_speed"],
            health["max"],
            health["limp_below"],
            health["heal_per_h"],
            health["pain_resist"],
            learning.get("rate", 0.05),
            learning.get("max_shift", 0.5),
            learning.get("forget_per_h", 0.01),
            diet.get("hunt_hunger", 0),
            diet.get("stalk_distance", 10),
            diet.get("chase", motion["flee_speed"]),
            diet.get("bite", 5),
            diet.get("reach", 1.2),
            diet.get("give_up", 40),
        ),
    )


def compile_world(program, moving, actor, init, steps, elements=False):
    animals = [(i, m) for i, m in moving if m["kind"] == "fauna"]
    if not animals:
        return
    origins, actions, tasks, nodes, edges, groups = [], [], [], [], [], {}
    animals_by_name = {}
    for i, m in animals:
        sp = m["definition"]
        if animals_by_name.setdefault(sp["species"], sp) != sp:
            raise ValueError("Dois cérebros para a mesma espécie na cena")
    ids = {key: i for i, key in enumerate(animals_by_name)}
    if len(ids) > 32:
        raise ValueError("Limite de 32 espécies por cena")
    profiles = [
        definitions(sp, ids, actions, tasks, nodes, edges)
        for sp in animals_by_name.values()
    ]
    for i, m in animals:
        sp = m["definition"]
        a = m["agent"]
        traits, quirks = a["detail"]["traits"], a["detail"]["quirks"]
        bonus = sum(
            1 << j
            for j, name in enumerate(names(sp))
            if any(" " + name in " " + q.lower() for q in quirks)
        )
        groups.setdefault(m["group"], len(groups))
        body = m["body"]
        angle = len(origins) * 2.399963
        origins.append(
            record(
                i,
                ids[sp["species"]],
                groups[m["group"]],
                int(m["seat"]),
                bonus,
                point(m["center"]),
                point(m["half"]),
                point((4 * math.cos(angle), 4 * math.sin(angle))),
                wide(m["state"]),
                wide(m["stream"]),
                floats(
                    *(
                        traits[k]
                        for k in (
                            "Fear",
                            "Curiosity",
                            "Energy",
                            "Appetite",
                            "Aggro",
                            "Stubborn",
                        )
                    )
                ),
                floats(
                    *(
                        a["needs"][k]
                        for k in (
                            "Hunger",
                            "Thirst",
                            "Fatigue",
                            "Mark",
                            "Fight",
                            "Safety",
                        )
                    )
                ),
                floats(*body.get("rates", (0, 0))),
                floats(
                    *(
                        body.get(k, 0)
                        for k in (
                            "radius",
                            "ease",
                            "turn",
                            "reach",
                            "strength",
                            "limit",
                        )
                    )
                ),
            )
        )
    scene = animals[0][1]
    sites = [
        record(site(p["kind"], ""), point(p["at"]), number(p["radius"]))
        for p in scene["sites"]
    ]
    count = len(animals)
    program.fields.append(f"wild::Animal animals[{count}]; wild::Clock ecology;")
    init.append("vars.ecology={};")
    if program.terrain:
        init.extend(f"terrain.place(s.object[{slot}].pos);" for slot, _ in animals)
    eye = f"s.object[{actor}].pos" if actor >= 0 else "s.eye"
    steps.append("{")
    for typ, key, rows in (
        ("Origin", "origin", origins),
        ("Species", "species", profiles),
        ("Activity", "activities", actions),
        ("Step", "tasks", tasks),
        ("Reaction", "nodes", nodes),
        ("Edge", "edges", edges),
        ("Site", "places", sites),
    ):
        steps.append(
            f"static constexpr wild::{typ} {key}[]={{" + (",".join(rows) or "{}") + "};"
        )
    terrain = "&terrain" if program.terrain else "nullptr"
    clock = (
        "vars.climate.hour,vars.climate.storm,wild::P{vars.climate.x,vars.climate.z}.limit(6.f)*(1.f/6)"
        if elements
        else "-1.f,false,{}"
    )
    steps.extend(
        [
            f"const wild::Tables catalog={{origin,species,activities,tasks,nodes,edges,places,{count},{len(sites)},"
            f"{clock},{terrain}}};",
            f"wild::tick(s,catalog,vars.animals,vars.ecology,vars.tick30,{eye},slideCircle);",
            "}",
        ]
    )
