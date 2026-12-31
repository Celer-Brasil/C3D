"""Cena extraida pelo addon Godot -> pacote C3M1 e aplicativo CelerOS."""
import argparse
import base64
import glob
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from modelkit import Mesh, DOUBLE, GLOW, VERTEX_RGB, linear, texture565, write_pack
from platforms.godot.gdscript import compile_behavior, referenced_nodes
from platforms.godot import bundle, device, world
from platforms.godot.archive import archive
from platforms.godot.noderun import node, run_node
from platforms.godot.report import failure as report_failure


ADAPTIVE = dict(max_scale=6, budget_ms=18.0, recover_ms=15.5)


def adaptive_scale(scene):
    """(ampliacao maxima, orcamento_ms, recuperacao_ms) da resolucao adaptativa,
    ou (0, 0, 0) quando o projeto desliga. O guia recomenda 6x: em 8x o quadro
    interno cai para 128 x 75 e a perda de detalhe nao rendeu FPS na placa."""
    options = scene.get("adaptive", ADAPTIVE)
    if options is False:
        return 0, 0.0, 0.0
    if not isinstance(options, dict) or options.keys() - ADAPTIVE.keys():
        raise ValueError("adaptive: use false ou um objeto com max_scale, budget_ms e recover_ms")
    scale, budget, recover = (options.get(k, v) for k, v in ADAPTIVE.items())
    if type(scale) is not int or scale not in (4, 6, 8):
        raise ValueError("adaptive.max_scale: use 4, 6 ou 8")
    if not (isinstance(budget, (int, float)) and isinstance(recover, (int, float))
            and 0 < recover < budget <= 1000):
        raise ValueError("adaptive: recover_ms precisa ser positivo e menor que budget_ms")
    return scale, float(budget), float(recover)


def offenders(models, labels, count=3):
    """Os caminhos no Godot e o tamanho das maiores malhas, para o limite dizer onde cortar."""
    ranked = sorted(models.items(), key=lambda item: -len(item[1].faces))[:count]
    return ", ".join(f"{labels.get(name, name)} ({len(mesh.faces)} tris)" for name, mesh in ranked) + "."


def camera_options(cameras, objects):
    selected = cameras if len(cameras) == 1 else [c for c in cameras if c["current"]]
    if len(selected) != 1:
        raise ValueError("Defina uma Camera3D atual (Current).")
    camera = selected[0]
    eye, forward = camera["eye"], camera["forward"]
    x, y, z = forward
    pitch = math.degrees(math.atan2(-z, math.hypot(x, y)))
    if not camera["valid"] or abs(pitch) > 85:
        raise ValueError(camera["path"] + ": use perspectiva sem roll ou offsets e inclinacao ate 85 graus.")
    # Pivo projetado no eixo optico: preserva a vista inicial sem exigir marcador.
    center = [sum(axis) / len(objects) for axis in zip(*(o["at"] for o in objects))]
    distance = max(0.5, sum((c - e) * d for c, e, d in zip(center, eye, forward)))
    target = [e + distance * d for e, d in zip(eye, forward)]
    focal = 0.5 / math.tan(math.radians(camera["fov"]) / 2)
    if camera["vertical"]:
        # O foco do C3D vale para a largura. Godot abre o campo vertical e
        # mostra na horizontal a proporcao da viewport do projeto, nao a do
        # painel da S31: e o enquadramento que o jogador ve no PC e no celular.
        width, height = camera.get("viewport") or (1024, 600)
        focal *= height / width
    return dict(target=target, distance=distance, maxDistance=max(32, distance * 2),
                yaw=math.degrees(math.atan2(-y, -x)), pitch=pitch, focal=focal)


def convert(obj, textures=(), cache=None):
    if cache is None:
        cache = {}
    bones = obj.get("bones", [])
    if len(bones) > 24 or any(not -1 <= b["parent"] < i for i, b in enumerate(bones)):
        raise ValueError(obj["path"] + ": hierarquia de ossos invalida.")
    model = Mesh([(b["name"], bones[b["parent"]]["name"] if b["parent"] >= 0 else None, b["offset"])
                  for b in bones] or [("root", None, (0, 0, 0))])
    model.reflective = bool(obj.get("metal"))
    for surface in obj["surfaces"]:
        points, indices = surface["points"], surface["indices"]
        if len(points) + len(model.verts) > 2048:
            raise ValueError(obj["path"] + ": limite de 2048 vertices por malha.")
        first = len(model.verts)
        if len(indices) % 3 or any(i < 0 or i >= len(points) for i in indices):
            raise ValueError(obj["path"] + ": indices de triangulos invalidos.")
        flags = (DOUBLE if surface["double"] else 0) | (GLOW if surface["glow"] else 0)
        if "colors" in surface:
            if len(surface["colors"]) != len(points):
                raise ValueError(obj["path"] + ": forneca uma cor por vertice.")
            flags |= VERTEX_RGB
            model.colors.update((first+i, linear(c)) for i, c in enumerate(surface["colors"]))
        colors = surface.get("face_colors")
        faces = [(indices[i:i+3], surface["color"] if colors is None else colors[i//3], flags)
                 for i in range(0, len(indices), 3)]
        if "texture" in surface:
            from PIL import Image
            key = (surface["texture"], surface["repeat"], surface.get("alpha"), surface.get("cutoff"))
            if key not in cache:
                with Image.open(io.BytesIO(base64.b64decode(textures[key[0]]))) as image:
                    cache[key] = texture565(image, repeat=(key[1],) * 2, mipmaps=4, alpha=key[2], cutoff=key[3])
            model.add(model.names[0], points, faces, uv=surface["uv"], texture=cache[key])
        else:
            model.add(model.names[0], points, faces)
        # Calcular as normais com a superficie inteira em repouso antes de
        # passar cada vertice para o espaco local de sua articulacao.
        if bones:
            joints = surface.get("joints", [])
            if len(joints) != len(points) or any(not 0 <= j < len(bones) for j in joints):
                raise ValueError(obj["path"] + ": indices de ossos invalidos.")
            for i, joint in enumerate(joints, first):
                point, normal, _ = model.verts[i]
                model.verts[i] = (point - bones[joint]["pivot"], normal, joint)
    if any(not -32768 <= round(v * 2048) <= 32767 for p, _, _ in model.verts for v in p):
        raise ValueError(obj["path"] + ": vertice fora de [-16, 16) m em relacao ao pivo.")
    if "clip" in obj:
        clip = obj["clip"]
        rows = clip["samples"]
        count = len(rows) - int(not clip["loop"])

        if count < 1 or any(len(row) != 3+3*len(model.bones) for row in rows):
            raise ValueError(obj["path"] + ": pose incompleta.")

        def pose(t):
            row = rows[round(t * count)]
            return {name: row[3+3*i:6+3*i] for i, name in enumerate(model.names)}, row[:3]

        model.clip("auto", count / clip["fps"], pose, clip["loop"], clip["fps"])
    if not model.faces:
        raise ValueError(obj["path"] + ": malha sem triangulos validos.")
    # Uma cor comum aos tres cantos cabe na propria face. Em regioes
    # emissivas sem UV, a normal nao afeta a cor e as posicoes podem ser unidas.
    if not model.reflective and not obj.get("deform") and not model.uv and not bones and all(f[4] & GLOW and
            (not f[4] & VERTEX_RGB or model.colors[f[0]] == model.colors[f[1]] == model.colors[f[2]])
            for f in model.faces):
        model.faces = [(a, b, c, model.colors[a] if fl & VERTEX_RGB else color, fl & ~VERTEX_RGB)
                       for a,b,c,color,fl in model.faces]
        model.colors.clear()
        if "end" in obj or (not obj.get("sway") and len(model.cuts) == 2 and not obj.get("particles")):
            points, verts, remap = {}, [], []
            for vertex in model.verts:
                key = tuple(vertex[0])
                if key not in points:
                    points[key] = len(verts)
                    verts.append(vertex)
                remap.append(points[key])
            model.verts = verts
            model.faces = [(remap[a],remap[b],remap[c],color,fl) for a,b,c,color,fl in model.faces]
            model.cuts = [(0, 0), (len(model.verts), len(model.faces))]
    return model


def static_batches(scenery):
    """Agrupa superficies vizinhas sem alterar o pivo de objetos controlados."""
    # O pivo horizontal usa passos de 1/256 m, o vertice usa 1/2048 m.
    # Calcular os limites em inteiros evita arredondar duas vezes em uma emenda.
    def batch(group, pivot):
        parts = []
        for surface, points, path in group:
            relative = [[(v - 8 * origin) / 2048 for v, origin in zip(point, pivot)] for point in points]
            parts.append(dict(surface, points=relative))
        return dict(path=group[0][2], at=[v / 256 for v in pivot], surfaces=parts)

    group, count, pivot = [], 0, None
    # Ordenacao espacial estavel. Cada superficie conserva seus indices, UV e material.
    for obj in sorted(scenery, key=lambda o: tuple(o["at"])):
        for surface in obj["surfaces"]:
            points = [tuple(round((v + origin) * 2048) for v, origin in zip(point, obj["at"]))
                      for point in surface["points"]]
            if not points or len(points) > 2048:
                raise ValueError(obj["path"] + ": use de 1 a 2048 vertices por superficie estatica.")
            lower = [(max(axis) - 32767 + 7) // 8 for axis in zip(*points)]
            upper = [(min(axis) + 32768) // 8 for axis in zip(*points)]
            # A altura do objeto e enviada em mm. Passos de 1/8 m sao exatos nos dois formatos.
            lower[2] = (lower[2] + 31) // 32 * 32
            upper[2] = upper[2] // 32 * 32
            for j in (0, 1):
                lower[j] = max(lower[j], -32768)
                upper[j] = min(upper[j], 32767)
            if any(a > b for a, b in zip(lower, upper)):
                raise ValueError(obj["path"] + ": superficie estatica fora do alcance da C3D.")
            if group and (count + len(points) > 2048 or
                          any(a > d or b < c for a, b, c, d in zip(lower, upper, lo, hi))):
                yield batch(group, pivot)
                group, count = [], 0
            if group:
                lo = list(map(max, lo, lower))
                hi = list(map(min, hi, upper))
            else:
                lo, hi = lower, upper
            pivot = [(a+b)//2 for a, b in zip(lo, hi)]
            pivot[2] = pivot[2] // 32 * 32
            group.append((surface, points, obj["path"]))
            count += len(points)
    if group:
        yield batch(group, pivot)


def particle_batches(obj):
    """Cada lote tem um pivo central para descarte e ate 23 trajetorias."""
    if "particles" not in obj:
        yield obj
        return
    config = obj["particles"]
    items = config["items"]
    verts = sum(len(s["points"]) for s in obj["surfaces"])
    tris = sum(len(s["indices"])//3 for s in obj["surfaces"])
    if not verts or verts > 2048 or not tris or tris*len(items) > world.TRIANGLES or not 1 <= len(items) <= 256:
        raise ValueError(obj["path"] + ": reduza a quantidade ou a malha das particulas.")
    size = min(23, 2048//verts)
    for start in range(0, len(items), size):
        chunk = items[start:start+size]
        bones, surfaces = [], []
        for i in range(len(chunk)+1):
            bones.append(dict(name=f"p{i}", parent=-1, offset=[0,0,0], pivot=[0,0,0]))
        for joint, (_, _, _, scale) in enumerate(chunk, 1):
            for surface in obj["surfaces"]:
                points = [[v*scale for v in p] for p in surface["points"]]
                surfaces.append(dict(surface, points=points, joints=[joint]*len(points)))
        yield dict(obj, path=f"{obj['path']}[{start}]", bones=bones, surfaces=surfaces,
                   particles=dict(config, items=chunk))


def level(scene, prefix, destinations):
    controllers = scene.get("controllers", [])
    regions = scene.get("regions", [])
    scenery = scene.get("scenery", [])
    references = referenced_nodes(scene["objects"] + controllers)
    separate = [o for o in scenery if o["path"] in references]
    grouped = [o for o in scenery if o["path"] not in references]
    batches = list(static_batches(grouped))
    objects = [part for obj in scene["objects"] for part in particle_batches(obj)] + separate + batches
    triangle_budget = scene.get("triangle_budget", world.TRIANGLES) if scene.get("app1") else world.TRIANGLES
    limit = 64 if "canvas" in scene and (not regions or scene.get("app1")) else world.SLOTS
    if (not objects and not regions) or len(objects) > limit or len(scene["lights"]) > 6:
        raise ValueError(f"Use de 1 a {limit} objetos apos o agrupamento e ate 6 luzes visiveis.")
    camera = camera_options(scene["cameras"], scene["objects"] + scenery + regions)
    models, positions = {}, []
    instances = []
    events = dict(scene.get("events", {}), destinations=destinations, controllers=controllers,
                  actions=scene.get("actions", {}))
    scripts = compile_behavior(objects, events, instances)
    current = next(c for c in scene["cameras"] if len(scene["cameras"]) == 1 or c["current"])
    follow = current.get("follow")
    if follow is not None and (not 0 <= follow < len(objects) or "radius" not in objects[follow]):
        raise ValueError("Camera sem personagem")

    scripts.deadzone = float(current.get("deadzone", 0))
    if not math.isfinite(scripts.deadzone) or scripts.deadzone < 0 or (scripts.deadzone and follow is None):
        raise ValueError("c3d_deadzone exige Camera3D de seguimento e margem em metros")
    scripts.ocean = bool(scene.get("ocean"))
    if events.get("storm") and not scripts.ocean:
        raise ValueError("c3d_storm exige c3d_ocean")
    for slot, obj in enumerate(objects):
        if "buoyancy" in obj:
            arms = obj["buoyancy"]
            if (not scripts.ocean or "radius" not in obj or len(arms) != 2
                    or not all(0.1 <= d <= 128 for d in arms)):
                raise ValueError(obj["path"] + ": c3d_buoyancy exige corpo no oceano e apoios em metros.")
            scripts.buoyancy[slot] = arms
    if scripts.ocean and not scene.get("app1"):
        if (follow is None or current["eye"][2] < 2 or
                camera["pitch"] < 5 + math.degrees(math.atan(300 / (1024 * camera["focal"])))):
            raise ValueError("c3d_ocean exige camera de seguimento acima do mar, sem horizonte.")
        if any(o.get("sway") for o in objects):
            raise ValueError("Use c3d_ocean ou c3d_sway em cada cena.")
    placed = len(objects)
    objects = objects + instances
    if len(objects) > limit:
        raise ValueError(f"{len(objects)} malhas incluindo instancias. Limite de {limit}.")
    actor = -1
    texture_cache = {}
    for i, obj in enumerate(objects):
        x, y, z = obj["at"]
        if any(not -32768 <= math.floor(v * 256 + 0.5) <= 32767 for v in (x, y)):
            raise ValueError(obj["path"] + ": posicao horizontal fora de [-128, 128) m.")
        positions.append(dict(x=x, y=y, z=z, mesh=f"{prefix}m{i}"))
        if "clip" in obj:
            clip = obj["clip"]
            if not 0.001 <= clip["speed"] <= 1000:
                raise ValueError(obj["path"] + ": velocidade de animacao fora do intervalo.")
            positions[-1]["animation"] = dict(speed=clip["speed"], mode="pingpong" if clip["pingpong"] else "default")
        if "radius" in obj and actor == -1:
            actor = i
        models[f"{prefix}m{i}"] = convert(obj, scene.get("textures", []), texture_cache)
    emitters = {i: o["particles"] for i, o in enumerate(objects) if "particles" in o}
    for slot, data in emitters.items():
        life = data["lifetime"]
        models[positions[slot]["mesh"]].motion_radius = (
            max(math.hypot(*p) + life*math.hypot(*v) for p, v, _, _ in data["items"])
            + 0.5*math.hypot(*data["gravity"])*life*life)
    # Instancias reservadas, scripts e clips podem mudar a pose a cada quadro.
    fixed = [i for i, obj in enumerate(objects[:placed])
             if not any(k in obj for k in ("clip", "script", "radius", "particles", "rigid"))]
    # O controle do personagem fixa a camera, exceto em modo de seguimento.
    # Nunca congelar objetos alcancaveis por referencias de scripts.
    scripts.static_geometry = len(fixed) == len(objects) and not controllers and not references
    layer = 0
    # Bullet envia as poses pelo core_set e usa câmera fixa. Reservar a
    # camada estática apenas quando há objetos que podem ser reaproveitados.
    dynamic_canvas = "canvas" in scene and not scene.get("moving_camera") and bool(fixed) and len(fixed) < len(objects)
    if not regions and (actor >= 0 or dynamic_canvas) and follow is None:
        background = [i for i in fixed if objects[i]["path"] not in references]
        if dynamic_canvas or batches or sum(len(models[positions[i]["mesh"]].faces) for i in background) >= 512:
            layer = sum(1 << i for i in background)
    fixed = [i for i in fixed if not layer & (1 << i)]
    # Detalhes opcionais com orientacao fixa. O rasterizador prioriza atores e
    # seleciona apenas as laminas que cabem no saldo de faces do quadro.
    fixed_models = list(models.values())
    ordinary = []
    repeated = {}
    plane = None
    for i, obj in enumerate(objects):
        if not obj.get("sway"):
            ordinary.append(fixed_models[i])
            continue
        m = fixed_models[i]
        if ((not scene.get("app1") and (actor < 0 or not obj.get("script"))) or obj.get("bones") or m.uv or "radius" in obj
                or "particles" in obj
                or "clip" in obj or len(m.faces) > triangle_budget//2
                or abs(current["forward"][1]) > 0.00001 or any(not f[4] & GLOW for f in m.faces)):
            raise ValueError(obj["path"] + ": c3d_sway exige camera alinhada a X e malha simples sem luz ou textura")
        if follow is not None:
            if plane is None:
                plane = obj["at"][2] + m.verts[0][0][2]
            if any(abs(obj["at"][2] + v[0][2] - plane) > 0.00001 for v in m.verts):
                raise ValueError(obj["path"] + ": c3d_sway com camera movel exige um unico plano horizontal")
        for a, b, c, _, flags in m.faces:
            if flags & VERTEX_RGB and not (m.colors[a] == m.colors[b] == m.colors[c]):
                raise ValueError(obj["path"] + ": use uma cor por triangulo em c3d_sway")
        scripts.sway |= 1 << i
        # A geometria de faixas repetidas e identica, inclusive a divisao por nucleo.
        source = json.dumps(obj["surfaces"], sort_keys=True)
        key = positions[i]["mesh"]
        if source in repeated:
            positions[i]["mesh"] = repeated[source]
            del models[key]
        else:
            repeated[source] = key
    triangles = sum(len(m.faces) for m in ordinary)
    if scripts.sway:
        details = sum(len(m.faces) for m in fixed_models)-triangles
        scripts.dense = follow is None and details >= 10000
        print(f"C3D: detalhes ao vento={details} (LOD ate {10000 if scripts.dense else triangle_budget})")
    table, (slots, extra, left, right), total = world.prepare(
        regions, models, prefix, lambda obj: convert(obj, scene.get("textures", []), texture_cache))
    # Nomes das malhas no indice -> caminhos no Godot, para as mensagens de limite.
    labels = {positions[i]["mesh"]: objects[i]["path"] for i in range(len(objects))}
    labels.update({row[0]: item["path"] for row, item in zip(table, regions)})
    if len(objects) + slots > limit:
        raise ValueError(f"{len(objects)+slots} objetos simultaneos. Reduza Visibility Range (limite {limit}). "
                         "Objetos da cena: " + ", ".join(o["path"] for o in objects[:4])
                         + (", ..." if len(objects) > 4 else "") + ".")
    if triangles + extra > triangle_budget:
        raise ValueError(f"{triangles+extra} triangulos simultaneos: limite de {triangle_budget}. "
                         "Reduza Visibility Range ou a geometria de " + offenders(models, labels))
    load = [left, right]
    for model in sorted(ordinary, key=lambda m: -len(m.faces)):
        split = min(model.cuts, key=lambda cut: max(load[0] + cut[1], load[1] + len(model.faces) - cut[1]))
        if max(load[0] + split[1], load[1] + len(model.faces) - split[1]) > triangle_budget//2:
            # Nao dividir ao meio se um nucleo ja recebeu mais geometria.
            target = (load[1] + len(model.faces) - load[0]) // 2
            world.split_mesh(model, max(0, min(len(model.faces), target)))
            split = model.cuts[0]
        model.cuts = [split]
        load[0] += split[1]
        load[1] += len(model.faces) - split[1]
    if max(load) > triangle_budget//2:
        raise ValueError(f"Mais de {triangle_budget//2} triangulos em um lote. Divida em partes menores "
                         "as malhas de " + offenders(models, labels))
    if scene.get("compact_opaque"):
        removed = sum(world.compact_opaque(m) for m in ordinary)
        if removed:
            triangles -= removed
            print(f"APP1: {removed} triângulos opacos duplicados removidos")
    # O corte pode duplicar vertices. Reservar o cache depois da divisao.
    if scripts.atmosphere:
        # Ilhas e barcos sem textura podem receber a luz por face. A cena
        # com texturas usa a composicao RGB565 depois do teste de profundidade.
        sky = scripts.atmosphere
        if not math.isfinite(sky.get("ground", 0)) or len(sky.get("casters", ())) > 6:
            raise ValueError("c3d_ground ou c3d_casters invalido")
        slots = {obj["path"]: i for i, obj in enumerate(objects)}
        sky["profiles"] = []
        for path in sky.get("casters", ()):
            if path not in slots or slots[path] in fixed:
                raise ValueError(f"{path}: c3d_casters exige uma malha dinamica")
            slot = slots[path]
            sky["profiles"].append((slot, objects[slot]["surfaces"], slot in scripts.buoyancy))
        scripts.atmosphere["flat_sea"] = scripts.ocean and not fixed and all(
            not m.uv and all(face[4] in (GLOW, GLOW | DOUBLE) for face in m.faces) for m in models.values())
    cache = (sum(1 << i for i in fixed), sum(len(fixed_models[i].verts) for i in fixed), layer)
    if regions:
        print(f"C3D: {len(regions)} instancias por distancia, mundo={triangles+total} "
              f"simultaneos<={triangles+extra} lotes<={load}")
    if grouped:
        print(f"C3D: {len(grouped)} pecas fixas em {len(batches)} grupos")
    print(f"{scene.get('name', '')} objetos={len(objects)} triangulos={triangles}" +
          (" (fora dos grupos por distancia)" if regions else ""))
    setup = dict(objects=positions, regions=table, budget=2*max(load), environment=scene.get("environment", {}),
                 lights=scene["lights"], camera=camera, solids=scene.get("solids", []))
    return models, setup, (scripts, events.get("hud", []), follow, cache, emitters), actor


def compress_models(raw):
    """Um bloco LZ4 para os projetos que excedem a cota de assets do CelerOS."""
    import ctypes
    import ctypes.util
    lib = ctypes.util.find_library("lz4")
    if lib:
        encode = ctypes.CDLL(lib).LZ4_compress_HC
        encode.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        buf = ctypes.create_string_buffer(len(raw))
        size = encode(raw, buf, len(raw), len(raw), 12)
        return buf.raw[:size] if size else raw
    try:
        import lz4.block
    except ImportError as error:
        raise ValueError("Instale liblz4 ou o modulo Python lz4 para compactar os modelos.") from error
    return lz4.block.compress(raw, mode="high_compression", compression=12, store_size=False)


def package(scene, out):
    levels = scene.get("levels", [scene])
    if not 1 <= len(levels) <= 8:
        raise ValueError("Use de 1 a 8 cenas")
    destinations = {item["file"]: i for i, item in enumerate(levels) if item.get("file")}
    models, audio_files = {}, {}
    programs, settings, metadata = [], [], []
    for i, item in enumerate(levels):
        meshes, setup, program, actor = level(item, f"l{i}", destinations)
        models.update(meshes)
        settings.append(setup)
        programs.append(program)
        sounds = bundle.sounds(item.get("events", {}).get("audio", []), out, audio_files)
        metadata.append(dict(camera=setup["camera"], actor=actor, control=actor >= 0 or program[0].input_used,
                             tap=program[0].tap, audio=sounds))
    path = out / "models.bin"
    # Normais nunca consultadas em malhas inteiramente sem iluminacao.
    # Zerar esses bytes antes do LZ4 sem alterar os indices ou a precisao.
    for model in models.values():
        if not getattr(model, "reflective", False) and all(face[4] & GLOW for face in model.faces):
            model.verts = [(p, (0, 0, 0), bone) for p, _, bone in model.verts]
    index = write_pack(path, models)
    if path.stat().st_size >= 1024 * 1024:
        raise ValueError("models.bin precisa ter menos de 1 MiB no total.")
    print(f"cenas={len(levels)} models.bin={path.stat().st_size} bytes")
    # setup.js usa a mesma API de c3d.js. A placa so precisa da tabela de comandos.
    module = out / "models.js"
    wide = "canvas" in scene and (len(settings[0]["objects"]) > world.SLOTS or (scene.get("app1") and bool(settings[0]["regions"])))
    module.write_text("module.exports=" + json.dumps(dict(meshes=index, slots=64 if wide else world.SLOTS)) + ";\n")
    generated = run_node([HERE / "setup.js"], input=json.dumps(settings), timeout=10,
                         env=dict(os.environ, NODE_PATH=str(out.resolve())))
    if generated is None:
        raise ValueError("setup.js nao respondeu.")
    generated.check_returncode()
    commands = json.loads(generated.stdout)
    sway = any(program[0].sway for program in programs)
    ocean = any(program[0].ocean for program in programs)
    large = ocean or sway or any(cfg["budget"] > 4000 for cfg in settings)
    for program, cfg in zip(programs, settings):
        program[0].regions = world.selection(cfg["regions"], len(cfg["objects"]), index)
    # APP1 links its own arena. Size it to the conservative peak over
    # both cores, independently of the requested simplification budget.
    capacity = max(world.TRIANGLES, *(cfg["budget"] for cfg in settings)) if large else 4000
    if scene.get("app1") and "C3D_APP_RASTER_TRIANGLES" in os.environ:
        # Opt-in cap on post-clip storage, independent from source faces.
        capacity = int(os.environ["C3D_APP_RASTER_TRIANGLES"])
        if capacity not in range(1024, 16001, 2):
            raise ValueError("C3D_APP_RASTER_TRIANGLES deve ser par entre 1024 e 16000")
        large = True
    # Match core.cpp: Tri (84 B), row bounds (4 B) and six 16-bit refs.
    arena = 896 + (128 if capacity > 4000 else 0)
    arena += (max(0, capacity - 5000) * 100 + 1023) // 1024
    scripts = bundle.native(programs, commands, large, capacity)
    if any(o.get("deform") for o in scene.get("objects", [])):
        scripts = "#define C3D_DEFORM_MESH\n" + scripts
    if wide:
        arena += 64
        scripts = "#define C3D_WIDE_BODIES\n" + scripts
    # Cor uniforme por face. Verificar os modelos ja convertidos, inclusive
    # particulas e instancias. O perfil Godot nao exporta nevoa ou sombras.
    if not any(p[0].atmosphere for p in programs) and not scene.get("app_atmosphere") and all(
           not getattr(mesh, "reflective", False) and not mesh.uv and all((face[4] & (GLOW | VERTEX_RGB)) == GLOW for face in mesh.faces)
           for mesh in models.values()):
        scripts = "#define C3D_FLAT_MATERIALS\n" + scripts
    if any(program[3][2] for program in programs):
        print("C3D: fundo com profundidade em cache (+600 KiB de PSRAM)")
        arena += 600
    if sway:
        arena += 384
        if any(program[0].dense for program in programs):
            arena += 256
    if ocean:
        print("C3D: oceano 3D adaptativo, ate 10000 triangulos com os atores")
    if path.stat().st_size > 256*1024 and not scene.get("app1"):
        raw = path.read_bytes()
        packed = compress_models(raw)
        if len(packed) < len(raw):
            path.write_bytes(packed)
            scripts = (f"#define C3D_LZ4_BYTES {len(packed)}\n#define C3D_MODEL_BYTES {len(raw)}\n" + scripts)
            arena += (len(raw)+1023)//1024
            print(f"C3D: pacote LZ4 {len(raw)} -> {len(packed)} bytes")
    # O que a S31 faz sozinha com esta cena. O relatorio de compatibilidade
    # mostra a lista ao lado das perdas, e nada aqui exige opcao do projeto.
    scale, budget, recover = adaptive_scale(scene)
    auto = scene.setdefault("auto", [
        "Mipmaps por triângulo em texturas minificadas",
        "Saída RGB565 por XespV no hart 1 nas escalas 2× e 4×, com autoteste e fallback escalar",
        "Geometria e pintura nos dois núcleos quando o firmware oferece forkFrame",
        "Luz difusa de malhas paradas reutilizada enquanto a câmera orbita",
    ])
    if scale:
        auto.insert(0, f"Resolução adaptativa: 2× → até {scale}× pelo custo medido de cada quadro")
    if "C3D_LZ4_BYTES" in scripts:
        auto.append("Pacote de modelos comprimido com LZ4")
    if os.environ.get("C3D_APP_FAST_PAINT", "1") == "1":
        scripts = "#define C3D_FAST_PAINT\n" + scripts
        auto.append("Faixas vazias aparadas por triângulo (C3D_FAST_PAINT)")
    if any(program[3][2] for program in programs):
        auto.append("Fundo estático com cor e profundidade em cache (camada de 512 × 300)")
    if any(cfg["regions"] for cfg in settings):
        auto.append("Visibility Range como LOD por distância")
    metadata[0]["kb"] = arena + max(128, path.stat().st_size//1024 + 1)
    print(f"C3D: reserva={metadata[0]['kb']} KiB, lotes comuns={capacity} triangulos")
    if bundle.warm_level(programs) is not None:
        metadata[0]["prewarm"] = True
    if "canvas" in scene:
        w, h, key = scene["canvas"]
        offset = metadata[0]["kb"] * 1024
        if offset + 2*w*h > 6144*1024:
            raise ValueError("Atlas 2D e modelos 3D ultrapassam os 6 MiB do renderizador")
        scripts = (f"#define C3D_CANVAS_OFFSET {offset}\n#define C3D_CANVAS_W {w}\n"
                   f"#define C3D_CANVAS_H {h}\n#define C3D_CANVAS_KEY {key}\n" + scripts)
    catalog = dict(levels=metadata)
    # Teclado, mouse e gamepad do InputMap entram pelo barramento Input, que o
    # firmware so expoe com a permissao "input". Pedir apenas quando o projeto os usa.
    for item, meta in zip(levels, metadata):
        meta["bus"] = item.get("bus") or {}
    if wide:
        catalog["slots"] = 64
    # main.js liga a escala adaptativa do c3d.js com estes limites. False desliga.
    catalog["adaptive"] = (dict(max_scale=scale, budget_ms=budget, recover_ms=recover)
                           if scale else False)
    scene["adaptive_config"] = catalog["adaptive"]
    scene["stats"] = dict(triangles=sum(len(m.faces) for m in models.values()), meshes=len(models),
                          objects=sum(len(cfg["objects"]) for cfg in settings),
                          reserve_kib=metadata[0]["kb"], models_bytes=path.stat().st_size)
    # Limite do CelerOS por arquivo de dados. O indice do pack continua absoluto.
    chunk = 128 * 1024
    if path.stat().st_size > chunk:
        raw = path.read_bytes()
        catalog["parts"] = []
        for i, start in enumerate(range(0, len(raw), chunk)):
            part = raw[start:start+chunk]
            (out / f"models{i or ''}.bin").write_bytes(part)
            catalog["parts"].append(len(part))
    module.write_text("module.exports=" + json.dumps(catalog, separators=(",", ":")) + ";\n")
    for src in [ROOT / "c3d.js", ROOT / "orbit.js", HERE / "main.js"]:
        shutil.copyfile(src, out / src.name)
    manifest = dict(name=scene["name"], packageName="local.c3d." + scene["name"].lower(),
                    version="0.1.0", api=62, type="App", category="Utility", author="C3D",
                    description="Arraste para andar e toque para sair." if metadata[0]["control"] else
                    "Arraste para girar, use dois dedos para zoom e toque para sair.",
                    boards=["guition-s31"], requires=["native", "psram"], permissions=[], topbar=False)
    if metadata[0]["tap"]:
        manifest["description"] = "Arraste para andar, toque para agir e use dois dedos para sair."
    if any(meta["bus"] for meta in metadata):
        manifest["permissions"].append("input")
    if scene.get("game"):
        manifest.update(type="Game", category="Games")
    (out / "app.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return scripts


def preview(app, image, ms, poses=None):
    from PIL import Image
    # Os comandos da propria API ES5 alimentam a mesma unidade C++ da S31.
    exe = app.parent / ".preview"
    subprocess.run(["c++", "-std=c++17", "-O2", "-I", app.parent, HERE / "preview.cpp", "-o", exe], check=True)
    # Node 24 can crash on the long Atol touch replay. Only the command
    # generator runs here. The C++ preview still handles physics and drawing.
    generated = run_node([HERE / "preview.js", app] + ([HERE / "main.js"] if poses is not None else []),
                         env=dict(os.environ, NODE_PATH=str(app)), timeout=10, stable=bool(os.getenv("C3D_TOUCH_TRACE")))
    if generated is None:
        raise ValueError("preview.js nao respondeu.")
    generated.check_returncode()
    commands = generated.stdout.encode()
    if poses is not None:
        commands += ("".join(f"{key} {value}\n" for key, value in poses)).encode()
    ppm = app.parent / "frame.ppm"
    pack = app.parent / "preview.bin"
    pack.write_bytes(b"".join(part.read_bytes() for part in sorted(app.glob("models*.bin"))))
    subprocess.run([exe, pack, ppm, str(ms)], input=commands, check=True)
    with Image.open(ppm) as frame:
        frame.save(image)
    print(f"Previa C3D: {image}")


def deploy(sdk, port, app):
    manifest = json.loads((app / "app.json").read_text())
    board = device.Device(device.executable(sdk), port, app.name, manifest)
    print(board.check_storage())
    print(board.transfer(app, True))


def lint(sdk, app):
    """O verificador so le o pacote temporario. Uma queda ou trava do Node nao e
    erro do app: run_node repete sem JIT e nunca repete um erro de validacao."""
    checker = sdk / "tools/app_lint/lint.js"
    if checker.is_file():
        node([checker, app], timeout=30)


def sdk_path():
    """O CelerOS escolhido em CELEROS_ROOT, ou o irmão desta pasta, se tiver o builder."""
    sdk = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")).resolve()
    return sdk if (sdk / "tools/native/build_core.py").is_file() else None


def toolchain():
    """O GCC RISC-V do ESP-IDF, no PATH ou em ~/.espressif, como o build_core.py procura."""
    if shutil.which("riscv32-esp-elf-gcc"):
        return True
    return bool(glob.glob(os.path.expanduser("~/.espressif/tools/riscv32-esp-elf/*/*/bin/riscv32-esp-elf-gcc")))


def image_limit():
    """Bytes de imagem que o loader da S31 aceita, pelo firmware escolhido."""
    from platforms.godot.dynamics.build_native import s31_limits
    return s31_limits()[0] * 1024


def compile_renderer(app, folder, scene=None):
    """Compila o c3d.bin e confere as entradas e o orçamento do loader. Uma imagem
    grande demais recompila sem as faixas aparadas e, se ainda não couber, é
    recusada aqui em vez de falhar na hora de abrir o app na placa."""
    sdk = sdk_path()
    if not sdk:
        raise ValueError("Defina CELEROS_ROOT com o caminho do CelerOS.")
    command = [sys.executable, sdk / "tools/native/build_core.py", "--target", "esp32s31", "--io", "--video", "--swap",
               "--include", folder, "--src", HERE / "core.cpp", "--out", app / "c3d.bin"]

    def compile_module():
        proc = subprocess.run(command, text=True, capture_output=True)
        if proc.returncode:
            raise ValueError("compilação do módulo S31 falhou:\n" + proc.stderr[-3000:])
        print(proc.stdout, end="")
        # O carregador CLRN so conhece indices. Conferir a ordem antes de instalar.
        entries = re.findall(r"\[\d+\]\s+(core_\w+)", proc.stdout)
        if entries != ["core_set", "core_get", "core_frame", "core_slide", "core_sight", "core_step"]:
            raise ValueError("Entradas CLRN inesperadas. Confira a versao do SDK e a ordem de link.")
        return proc.stdout

    native = compile_module()
    image, limit = app / "c3d.bin", image_limit()
    behaviors = app.parent / "behaviors.inc"
    if image.stat().st_size > limit and "#define C3D_FAST_PAINT\n" in behaviors.read_text():
        print(f"C3D: imagem de {image.stat().st_size} B excede os {limit // 1024} KiB do loader. "
              "Recompilando sem faixas aparadas.")
        behaviors.write_text(behaviors.read_text().replace("#define C3D_FAST_PAINT\n", ""))
        if scene is not None:
            scene["auto"] = [item for item in scene.get("auto", []) if "C3D_FAST_PAINT" not in item]
        native = compile_module()
    if image.stat().st_size > limit:
        raise ValueError(f"c3d.bin tem {image.stat().st_size} B e o loader aceita {limit} B. "
                         "Reduza os scripts e controles do HUD, ou use um firmware com CLRN de 12 MiB.")
    return sdk, native


def write_report(path, scene, app=None):
    """Fundir o que o Python sabe no relatório JSON. O addon acrescenta erros e avisos depois."""
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    data.update(auto=scene.get("auto", []), adaptive=scene.get("adaptive_config"), stats=scene.get("stats", {}))
    if app is not None and (app / "c3d.bin").is_file():
        data["image_bytes"] = (app / "c3d.bin").stat().st_size
        data["image_limit_bytes"] = image_limit()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build(scene, desktop, ms=0, port=None, path=None, store=False, check=False, report=None):
    name = scene["name"]
    if not re.fullmatch("[A-Za-z][A-Za-z0-9]{0,23}", name):
        raise ValueError("Nomeie o no raiz com 1 a 24 letras ASCII ou digitos, iniciando por letra.")
    base = ROOT / "build/godot"
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as folder:
        app = Path(folder) / name
        app.mkdir()
        (app.parent / "behaviors.inc").write_text(package(scene, app))
        # O que a S31 fara sozinha com esta cena, visivel na saida e no relatorio.
        for item in scene.get("auto", []):
            print("C3D AUTO: " + item)
        if check:
            subprocess.run(["c++", "-std=c++17", "-fsyntax-only", "-I", folder, HERE / "preview.cpp"], check=True)
            # Com o SDK e a toolchain instalados, conferir também o módulo da S31:
            # entradas CLRN, tamanho da imagem e compilação RISC-V, sem placa.
            if sdk_path() and toolchain():
                compile_renderer(app, folder, scene)
                print(f"C3D: módulo S31 compilado: {(app / 'c3d.bin').stat().st_size} bytes.")
            else:
                print("C3D: SDK CelerOS ou toolchain RISC-V ausente. Módulo S31 não compilado.")
            if report:
                write_report(report, scene, app)
            print("C3D: conversao e verificacao C++ concluidas.")
            return
        if desktop:
            if report:
                write_report(report, scene)
            preview(app, base / (name + ".png"), ms)
            return
        sdk, _ = compile_renderer(app, folder, scene)
        lint(sdk, app)
        if report:
            write_report(report, scene, app)
        if path:
            if path.resolve().is_relative_to((base/name).resolve()):
                raise ValueError("Grave o ZIP fora da pasta do app")
            archive(app,path,store)
            return
        out = base / name
        if out.exists():
            previous = out / "models.js"
            known = set()
            if previous.is_file() and not previous.is_symlink():
                content = previous.read_text()
                if content.startswith('module.exports={"levels":'):
                    known.update(re.findall(r'"(sfx[0-9]+[.]wav)"', content))
                    if '"parts":' in content:
                        known.update(f"models{i}.bin" for i in range(1, 8))
            def generated(p):
                return p.name in known if p.suffix == ".wav" else (app / p.name).is_file()
            if out.is_symlink() or any(p.is_symlink() or not p.is_file() or not generated(p) for p in out.iterdir()):
                raise ValueError(f"{out} contem arquivos alheios ao build. Preserve-os em outro local.")
            out.rename(Path(folder) / ".previous")
        app.rename(out)
        print(f"App CelerOS: {out}")
        if port:
            deploy(sdk, port, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--s31-zip",type=Path)
    parser.add_argument("--store-zip",action="store_true")
    mode.add_argument("--deploy", metavar="PORTA")
    parser.add_argument("--ms", type=int, default=0)
    parser.add_argument("--report", type=Path, help="gravar otimizações automáticas e medidas neste JSON")
    args = parser.parse_args()
    try:
        if not 0 <= args.ms <= 60000:
            raise ValueError("Use previa entre 0 e 60000 ms.")
        build(json.loads(args.scene.read_text()), args.preview, args.ms, args.deploy, args.s31_zip, args.store_zip, args.check,
              args.report)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        report_failure(str(error))
        sys.exit(f"C3D: {error}")
