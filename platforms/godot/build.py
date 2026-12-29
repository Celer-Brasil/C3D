"""Cena extraida pelo addon Godot -> pacote C3M1 e aplicativo CelerOS."""
import argparse
import base64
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
from platforms.godot import bundle
from platforms.godot.archive import archive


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
        focal *= 600 / 1024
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
        faces = [(indices[i:i+3], surface["color"], flags) for i in range(0, len(indices), 3)]
        if "texture" in surface:
            from PIL import Image
            key = (surface["texture"], surface["repeat"])
            if key not in cache:
                with Image.open(io.BytesIO(base64.b64decode(textures[key[0]]))) as image:
                    cache[key] = texture565(image, repeat=(key[1],) * 2, mipmaps=4)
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
    if not verts or verts > 2048 or not tris or tris*len(items) > 4000 or not 1 <= len(items) <= 256:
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
    scenery = scene.get("scenery", [])
    references = referenced_nodes(scene["objects"]) if scenery else set()
    separate = [o for o in scenery if o["path"] in references]
    grouped = [o for o in scenery if o["path"] not in references]
    batches = list(static_batches(grouped))
    objects = [part for obj in scene["objects"] for part in particle_batches(obj)] + separate + batches
    if not 1 <= len(objects) <= 24 or len(scene["lights"]) > 6:
        raise ValueError("Use de 1 a 24 objetos apos o agrupamento e ate 6 luzes visiveis.")
    camera = camera_options(scene["cameras"], scene["objects"] + scenery)
    models, positions = {}, []
    instances = []
    events = dict(scene.get("events", {}), destinations=destinations)
    scripts = compile_behavior(objects, events, instances)
    current = next(c for c in scene["cameras"] if len(scene["cameras"]) == 1 or c["current"])
    follow = current.get("follow")
    if follow is not None and (not 0 <= follow < len(objects) or "radius" not in objects[follow]):
        raise ValueError("Camera sem personagem")

    placed = len(objects)
    objects = objects + instances
    if len(objects) > 24:
        raise ValueError(f"{len(objects)} malhas incluindo instancias. Limite de 24.")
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
             if not any(k in obj for k in ("clip", "script", "radius", "particles"))]
    # O controle do personagem fixa a camera, exceto em modo de seguimento.
    # Somente grupos sem script, animacao, referencia ou HUD podem ficar no fundo.
    layer = 0
    if actor >= 0 and follow is None and not events.get("hud") and batches:
        layer = ((1 << len(batches))-1) << (placed-len(batches))
    fixed = [i for i in fixed if not layer & (1 << i)]
    cache = (sum(1 << i for i in fixed), sum(len(models[positions[i]["mesh"]].verts) for i in fixed), layer)
    triangles = sum(len(m.faces) for m in models.values())
    if triangles > 4000:
        raise ValueError(f"{triangles} triangulos: limite de 4000 por cena.")
    # Uma superficie unica sempre cai no segundo lote de write_pack.
    # Distribua as malhas entre os nucleos sem separar faces de seus vertices.
    load = [0, 0]
    for model in sorted(models.values(), key=lambda m: -len(m.faces)):
        split = min(model.cuts, key=lambda cut: max(load[0] + cut[1], load[1] + len(model.faces) - cut[1]))
        model.cuts = [split]
        load[0] += split[1]
        load[1] += len(model.faces) - split[1]
    if max(load) > 2000:
        raise ValueError("Mais de 2000 triangulos em um lote. Divida a malha em partes menores.")
    if grouped:
        print(f"C3D: {len(grouped)} pecas fixas em {len(batches)} grupos")
    print(f"{scene.get('name', '')} objetos={len(objects)} triangulos={triangles}")
    setup = dict(objects=positions, environment=scene.get("environment", {}),
                 lights=scene["lights"], camera=camera, solids=scene.get("solids", []))
    return models, setup, (scripts, events.get("hud", []), follow, cache, emitters), actor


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
        metadata.append(dict(camera=setup["camera"], actor=actor, audio=sounds))
    path = out / "models.bin"
    index = write_pack(path, models)
    if path.stat().st_size >= 128 * 1024:
        raise ValueError("models.bin precisa ter menos de 128 KiB no total.")
    print(f"cenas={len(levels)} models.bin={path.stat().st_size} bytes")
    # setup.js usa a mesma API de c3d.js. A placa so precisa da tabela de comandos.
    module = out / "models.js"
    module.write_text("module.exports=" + json.dumps(dict(meshes=index)) + ";\n")
    commands = json.loads(subprocess.check_output(["node", HERE / "setup.js"], input=json.dumps(settings),
                          text=True, env=dict(os.environ, NODE_PATH=str(out.resolve())), timeout=10))
    scripts = bundle.native(programs, commands)
    if any(program[3][2] for program in programs):
        print("C3D: fundo com profundidade em cache (+600 KiB de PSRAM)")
        metadata[0]["kb"] = 1624
    module.write_text("module.exports=" + json.dumps(dict(levels=metadata), separators=(",", ":")) + ";\n")
    for src in [ROOT / "c3d.js", ROOT / "orbit.js", HERE / "main.js"]:
        shutil.copyfile(src, out / src.name)
    manifest = dict(name=scene["name"], packageName="local.c3d." + scene["name"].lower(),
                    version="0.1.0", api=62, type="App", category="Utility", author="C3D",
                    description="Arraste para andar e toque para sair." if metadata[0]["actor"] >= 0 else
                    "Arraste para girar, use dois dedos para zoom e toque para sair.",
                    boards=["guition-s31"], requires=["native", "psram"], permissions=[], topbar=False)
    (out / "app.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return scripts


def preview(app, image, ms):
    from PIL import Image
    # Os comandos da propria API ES5 alimentam a mesma unidade C++ da S31.
    exe = app.parent / ".preview"
    subprocess.run(["c++", "-std=c++17", "-O2", "-I", app.parent, HERE / "preview.cpp", "-o", exe], check=True)
    commands = subprocess.check_output(["node", HERE / "preview.js", app],
                                       env=dict(os.environ, NODE_PATH=str(app)), timeout=10)
    ppm = app.parent / "frame.ppm"
    subprocess.run([exe, app / "models.bin", ppm, str(ms)], input=commands, check=True)
    with Image.open(ppm) as frame:
        frame.save(image)
    print(f"Previa C3D: {image}")


def deploy(sdk, port, app):
    # info inclui dados privados: nunca imprimir a resposta bruta.
    cmd = [sys.executable, sdk / "tools/celerctl.py", "-p", port]
    info = json.loads(subprocess.check_output(cmd + ["info"], timeout=20))
    if info.get("board") != "guition-s31" or info.get("api", 0) < 62 or not info.get("sd"):
        raise ValueError("Requer Guition S31, API 62+ e microSD montado.")
    subprocess.run(cmd + ["apps", "install", "--sd", "--run", app], check=True)


def build(scene, desktop, ms=0, port=None, path=None, store=False):
    name = scene["name"]
    if not re.fullmatch("[A-Za-z][A-Za-z0-9]{0,23}", name):
        raise ValueError("Nomeie o no raiz com 1 a 24 letras ASCII ou digitos, iniciando por letra.")
    base = ROOT / "build/godot"
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as folder:
        app = Path(folder) / name
        app.mkdir()
        (app.parent / "behaviors.inc").write_text(package(scene, app))
        if desktop:
            preview(app, base / (name + ".png"), ms)
            return
        sdk = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")).resolve()
        builder = sdk / "tools/native/build_core.py"
        if not builder.is_file():
            raise ValueError("Defina CELEROS_ROOT com o caminho do CelerOS.")
        native = subprocess.check_output(
            [sys.executable, builder, "--target", "esp32s31", "--io", "--video", "--swap",
             "--include", folder, "--src", HERE / "core.cpp", "--out", app / "c3d.bin"], text=True)
        print(native, end="")
        # O carregador CLRN so conhece indices. Conferir a ordem antes de instalar.
        entries = re.findall(r"\[\d+\]\s+(core_\w+)", native)
        if entries != ["core_set", "core_get", "core_frame", "core_slide", "core_sight", "core_step"]:
            raise ValueError("Entradas CLRN inesperadas. Confira a versao do SDK e a ordem de link.")
        subprocess.run(["node", sdk / "tools/app_lint/lint.js", app], check=True)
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
    mode.add_argument("--s31-zip",type=Path)
    parser.add_argument("--store-zip",action="store_true")
    mode.add_argument("--deploy", metavar="PORTA")
    parser.add_argument("--ms", type=int, default=0)
    args = parser.parse_args()
    try:
        if not 0 <= args.ms <= 60000:
            raise ValueError("Use previa entre 0 e 60000 ms.")
        build(json.loads(args.scene.read_text()), args.preview, args.ms, args.deploy, args.s31_zip, args.store_zip)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"C3D: {error}")
