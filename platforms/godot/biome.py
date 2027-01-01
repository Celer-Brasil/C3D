"""Compile bounded, fixed-step components only for the addons used by the scene."""

import math


def reduce_props(objects, textures=()):
    from platforms.godot.dynamics import lod

    api = None
    species = {}
    for obj in objects:
        if "fauna_source" in obj:
            obj["surfaces"] = species[obj["fauna_source"]]
            continue
        if obj.get("addon") == "fauna":
            species[obj["path"]] = obj["surfaces"]
        budget = obj.get("face_target") or {"rocks": 96, "fence": 240, "fauna": 80}.get(obj.get("addon"))
        if not budget:
            continue
        total = sum(len(s["indices"]) // 3 for s in obj["surfaces"])
        for s in obj["surfaces"]:
            count = len(s["indices"]) // 3
            target = max(12, count * budget // max(1, total))
            if count > target:
                api = api or lod.optimizer()
                if (
                    obj.get("face_target")
                    and "texture" in s
                    and s["color"] == 0xFFFFFF
                    and not any(k in s for k in ("alpha", "colors"))
                ):
                    flat_lod(s, textures, target, obj.get("detail"))
                else:
                    lod.simplify(s, target, api, error=0.05)
        cost = sum(len(s["indices"]) // 3 for s in obj["surfaces"])
        print(f"{obj['path']} ({obj.get('addon', 'LOD')}): {total} -> {cost} triângulos")


def number(v):
    if not math.isfinite(v) or abs(v) > 100000:
        raise ValueError("Parâmetro de movimento inválido")
    return f"{float(v)}f"


def shallow(program, index, m, init, steps):
    cells = m["cells"]
    if len(cells) != 81 or len(m["bed"]) != 81:
        raise ValueError("Grade de água inválida")
    # Match set_reservoir: the exported velocities become conserved momenta.
    values = ",".join("{" + ",".join(map(number, (h, h * x, h * z))) + "}" for h, x, z in cells)
    bed = ",".join(map(number, m["bed"]))
    x, y = map(number, m["axis"][:2])
    edge = "initial" if m["fixed"] else "nullptr"
    ref = f"vars.grid{index}"
    program.fields.append(f"GDVector grid{index}[81], delta{index}[81]; bool reset{index};")
    init.append(f"vars.reset{index}=true;")
    steps.extend(
        [
            "{",
            f"static constexpr GDVector initial[81]={{{values}}};",
            f"static constexpr float bed[81]={{{bed}}};",
            f"if (vars.reset{index}) {{",
            f"    for (int j=0;j<81;++j) {ref}[j]=initial[j];",
            f"    vars.reset{index}=false;",
            "}",
            f"biome::shallow(s,s.object[{index}],{ref},vars.delta{index},bed,{edge},"
            f"{number(m['width'] / 9)},{x},{y});",
            "}",
        ]
    )


def compile_terrain(program, objects, gameplay):
    """One read-only height table for the whole party, including scenes without fauna."""
    animals = [o for o in objects if o.get("motion", {}).get("kind") == "fauna"]
    if not (animals or gameplay.get("hero") or gameplay.get("enemies")):
        return
    ground = next((o for o in objects if o.get("addon") == "terrain"), None)
    if not ground:
        return
    grid = ground.get("grid") or (animals and animals[0]["motion"].get("grid"))
    if not grid:
        raise ValueError(ground["path"] + ": o terreno para caminhada exige eixo Y vertical")
    xx, xz = grid["x"]
    zx, zz = grid["z"]
    points = ground["surfaces"][0]["points"]
    if len(points) != 289 or abs(xx*zz-xz*zx) < 1.e-8:
        raise ValueError(ground["path"] + ": grade de terreno inválida")
    heights = ",".join(str(round(p[2]*2048)) for p in points)
    basis = ",".join(map(number, (xx, xz, zx, zz)))
    origin = ",".join(map(number, ground["at"]))
    program.terrain = f"static constexpr GDTerrain terrain={{{basis},{{{origin}}},{{{heights}}}}};"


def footprints(program, index, objects, actor, gameplay, init, steps):
    """Map the VaelGo and grass_tramplers sources to their final object slots."""
    from .gameplay import slot_of

    field = objects[index]
    cfg = field["motion"].get("tracks")
    if not cfg:
        return ""
    vael = cfg["vael"]
    hero = actor
    enemies = {}
    if vael and gameplay.get("enemies"):
        for i, entry in enumerate(gameplay["enemies"]):
            enemies[slot_of(objects, entry["path"])] = i, entry["stats"]["body"]
    sources = []
    animal = -1
    for slot, obj in enumerate(objects):
        m = obj.get("motion", {})
        if m.get("kind") == "fauna":
            animal += 1
        active = f"s.slotVisible({slot})"
        dodge = "false"
        strength, height = .9, 1. if vael else -1.
        if "trample" in obj:
            settings = obj["trample"]
            radius = max(.1, min(2., settings["radius"]))
            strength = max(0., min(1., settings["strength"]))
            if vael:
                height = max(0., settings["height"])
        elif not vael:
            continue
        elif slot == hero:
            radius = -1.  # Width follows horizontal speed.
            if enemies or gameplay.get("hero"):
                active += " && !vars.hero.gone && !vars.hero.airborne"
                dodge = "vars.hero.dodge"
        elif m.get("kind") == "fauna":
            active += f" && vars.animals[{animal}].hp>0"
            radius = min(2., max(.18, m["body"].get("radius", .3))+.1)
        elif slot in enemies:
            foe, body = enemies[slot]
            active += f" && vars.foe[{foe}].hp>0"
            radius = min(2., max(.18, body)+.1)
        elif obj.get("villager") or any(n["path"] == obj["path"] for n in gameplay.get("players", [])):
            radius = .42
        else:
            continue
        sources.append((slot, active, radius, strength, height, dodge))
    if not sources:
        return ""
    rest = [round(p[2]*2048) for surface in field["surfaces"] for p in surface["points"][2::3]]
    if not 0 < len(rest) <= 128 or cfg["step"] <= 0 or cfg["recovery"] <= 0:
        raise ValueError(field["path"] + ": campo de pisoteio inválido")
    cells, feet = f"vars.marks{index}", f"vars.feet{index}"
    program.fields.append(f"GDVector marks{index}[{4*len(rest)}], feet{index}[{len(sources)}];")
    for data in (cells, feet):
        init.append(f"for (auto& p:{data}) p.z=0;")
    step = number(cfg["step"])
    for j, (slot, active, radius, strength, height, dodge) in enumerate(sources):
        steps.append(
            f"biome::tracks::follow(s,s.object[{index}],{cells},{feet}[{j}],s.object[{slot}].pos,"
            f"{active},{number(radius)},{number(strength)},{number(height)},{step},{dodge});"
        )
    decay = number(1 / (30 * max(.01, cfg["recovery"])))
    steps.append(f"biome::tracks::apply(s,s.object[{index}],{cells},{step},{decay});")
    return ",".join(map(str,rest))


def compile_motion(program, objects, actor, day=None, gameplay=None):
    from . import elements, fauna

    moving = [(i, o["motion"]) for i, o in enumerate(objects) if "motion" in o]
    if not moving and not program.fixed_steps and not day:
        return
    if gameplay and gameplay.get("hero"):
        from .gameplay import slot_of
        actor = slot_of(objects, gameplay["hero"]["path"])
    program.biome = True
    program.fields.append("unsigned carry, tick30;")
    init = ["vars.carry = vars.tick30 = 0;"]
    steps, input_code = program.fixed_steps.copy(), []
    elements.compile_day(program, day, init, steps)
    tracks = []
    for i, m in moving:
        obj = f"s.object[{i}]"
        kind = m["kind"]
        if kind == "grass":
            tops = footprints(program, i, objects, actor, gameplay or {}, init, tracks)
            if tops:
                steps.append(f"static constexpr int16_t tips{i}[]={{{tops}}};")
            rest = f",tips{i}" if tops else ""
            x, y = map(number, m["wind"][:2])
            if day and m.get("climate"):
                gain = number(m["climate"])
                steps.append(f"biome::blades(s,{obj},vars.tick30,vars.climate,{gain}{rest});")
            else:
                steps.append(f"biome::grass(s,{obj},vars.tick30,{x},{y}{rest});")
        elif kind == "water" and "cells" in m:
            shallow(program, i, m, init, steps)
        elif kind == "water":
            steps.append(f"biome::water(s,{obj},vars.tick30,{number(m['depth'])},{number(m['width'])});")
        elif kind in ("fauna", "gate"):
            continue  # Shared ecology step or interactive gate compiled with gameplay.
        elif kind == "puppet" and "parts" in m:
            from . import puppet

            puppet.compile_body(program, objects[i], i, init, input_code, steps)
        elif kind == "puppet":
            # Root response of a damped physical pendulum, with inertia
            # calculated from the actual PuppetKernel body distribution.
            program.tap = program.input_used = True
            mass, inertia = m["mass"], m["inertia"]
            if min(mass, inertia) < 0.01:
                raise ValueError("Rig sem inércia")
            w2 = min(144.0, 45.0 * mass / inertia)
            program.fields.append(f"float angle{i}, vel{i};")
            init.append(f"vars.angle{i} = vars.vel{i} = 0;")
            input_code.append(f"if (actionTap) vars.vel{i} = {number(min(7.0, 280.0 / inertia))};")
            steps.extend(
                [
                    f"vars.vel{i} += (-{number(w2)}*vars.angle{i} - {number(math.sqrt(w2))}*vars.vel{i})/30.f;",
                    f"vars.angle{i} += vars.vel{i}/30.f;",
                    f"{obj}.pitch = int(vars.angle{i}*10430.f);",
                ]
            )
        else:
            raise ValueError(f"Movimento de addon desconhecido: {kind}")
    fauna.compile_world(program, moving, actor, init, steps, bool(day))
    steps.extend(tracks)  # Trample at the new position, after the Noetic and combat steps.
    mask = sum(1 << i for i, _ in moving)
    steps.extend(
        ["#ifdef C3D_POSE_DAMAGE", f"s.changed[0] |= {mask}ull; s.changed[1] |= {mask}ull;", "#endif"]
    )
    program.addon_init.extend(init)
    program.steps.extend(
        [
            *input_code,
            "if (ms > 0) vars.carry += min(100, int(ms & 65535))*30u;",
            "while (vars.carry >= 1000u) {",
            "vars.carry -= 1000u; ++vars.tick30;",
            *steps,
            "}",
        ]
    )

    if program.day_cycle:
        sun, moon = int(day["sun"]), int(day["moon"])
        if not 0 <= sun < moon < 6:
            raise ValueError("Elements3D requer dois espaços de luz para Sol e Lua")
        moon_color = int(day["rows"][0]["moon"]["color"])
        program.steps.append(f"if (skyChanged) biome::illuminateSky(s,skyDay,vars.climate.time,vars.climate.key,"
                             f"{sun},{moon},{moon_color},{number(program.sky_gain)});")


def flat_lod(surface, textures, target, detail):
    """For explicitly budgeted opaque props, transfer atlas colours after
    decimation. UV seams don't constrain the reduced geometry on the S31."""
    import base64
    import ctypes as ct
    import io
    from ctypes.util import find_library

    import numpy as np
    from PIL import Image

    xyz = np.ascontiguousarray(surface["points"], dtype=np.float32)
    indices = np.ascontiguousarray(surface["indices"], dtype=np.uint32)
    uv = np.asarray(surface["uv"])
    if (
        xyz.shape != (len(xyz), 3)
        or uv.shape != (len(xyz), 2)
        or not np.isfinite(xyz).all()
        or not np.isfinite(uv).all()
        or indices.ndim != 1
        or indices.size % 3
        or indices.max() >= len(xyz)
    ):
        raise ValueError("Geometria inválida para LOD de atlas")
    api = ct.CDLL(find_library("meshoptimizer")).meshopt_simplifySloppy
    api.restype = ct.c_size_t
    api.argtypes = [
        ct.c_void_p,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_size_t,
        ct.c_size_t,
        ct.c_float,
        ct.c_void_p,
    ]
    reduced = np.empty_like(indices)
    # Subdivide more finely near the author-selected detail point. The
    # transformed coordinates are used only to choose the retained indices.
    metric = xyz
    if detail is not None:
        relative = xyz - np.array(detail, dtype=np.float32)
        radius = np.linalg.norm(relative, axis=1, keepdims=True)
        metric = np.ascontiguousarray(relative * (1.0 + 0.7 / (radius + 0.12)), dtype=np.float32)
    n = api(
        reduced.ctypes.data,
        indices.ctypes.data,
        len(indices),
        metric.ctypes.data,
        len(xyz),
        12,
        target * 3,
        1.0,
        None,
    )
    if n < 3:
        raise ValueError("LOD vazio, aumente c3d_faces")

    # Nearest original triangle centroid in local space, penalising normals
    # pointing away from the new face (e.g. the far side of a thin sleeve).
    def sample(idx):
        a, b, c = xyz[idx.reshape(-1, 3)].transpose(1, 0, 2)
        normal = np.cross(b - a, c - a)
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
        return np.column_stack(((a + b + c) / 3, normal * np.ptp(xyz, axis=0).max() * 0.015))

    source = sample(indices)
    dest = sample(reduced[:n])
    near = []
    for p in dest:
        d = source - p
        near.append(np.einsum("ij,ij->i", d, d).argmin())
    with Image.open(io.BytesIO(base64.b64decode(textures[surface["texture"]]))) as im:
        atlas = np.asarray(im.convert("RGB"), dtype=np.int32)
        texels = np.floor(uv[indices.reshape(-1, 3)[near]].mean(axis=1) * im.size).astype(int)
        if surface["repeat"]:
            texels %= im.size
        else:
            texels = texels.clip(0, np.array(im.size) - 1)
        colors = atlas[texels[:, 1], texels[:, 0]]
    kept, idx = np.unique(reduced[:n], return_inverse=True)
    if "joints" in surface:
        # The renderer reuses a projection basis while the joint is the
        # same. Sort only vertices, retaining the triangle and colour order.
        joints = np.asarray(surface["joints"], dtype=np.int32)[kept]
        order = np.argsort(joints, kind="stable")
        inverse = np.empty_like(order)
        inverse[order] = np.arange(len(order))
        idx = inverse[idx]
        kept = kept[order]
        surface["joints"] = joints[order].tolist()
    surface.update(
        points=xyz[kept].tolist(),
        indices=idx.reshape(-1).tolist(),
        face_colors=(colors @ [65536, 256, 1]).tolist(),
    )
    del surface["texture"], surface["uv"], surface["repeat"]
