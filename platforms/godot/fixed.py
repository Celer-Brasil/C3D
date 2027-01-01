"""Cenas de camera fixa e esqueletos de partes rigidas exportados pelo Godot."""
import base64
import hashlib
import zlib
from pathlib import Path
import tempfile
import packroom
import json
import math

import numpy as np

from PIL import Image
from modelkit import Mesh, texture565
from packroom import pack_room, view_data


def sample(rows):
    # Rz Ry Rx tem duas representacoes. Conservar o arco curto dos cotovelos
    # ao atravessar 90 graus em Y para o interpolador de angulos da placa.
    previous = np.zeros((len(rows[0]) // 3 - 1, 3))
    for row in rows:
        motion = [round(v * 2048) for v in row[:3]]
        if any(abs(v) >= 32768 for v in motion):
            raise ValueError("Raiz da animacao fora do intervalo C3M1")
        angles = np.asarray(row[3:]).reshape(-1, 3)
        alt = angles * [1, -1, 1] + math.pi
        options = (np.stack((angles, alt)) - previous + math.pi) % math.tau - math.pi
        use = np.sum(options**2, axis=2).argmin(axis=0)
        previous += options[use, np.arange(len(previous))]
        fixed = np.rint(previous.flatten() * (65536 / math.tau)).astype(int)
        yield motion + ((fixed + 32768) % 65536 - 32768).tolist()


def articulated(data):
    names = [b[0] for b in data["bones"]]
    if not 1 <= len(names) <= 24 or len(names) != len(set(names)):
        raise ValueError("Use ate 24 ossos de nomes distintos")
    bones = []
    for i, (name, parent, rest) in enumerate(data["bones"]):
        if not (-1 <= parent < i) or (parent == -1) != (i == 0):
            raise ValueError(f"{name}: hierarquia de ossos invalida")
        bones.append((name, names[parent] if parent >= 0 else None, rest))
    mesh = Mesh(bones)
    if not 1 <= len(data["vertices"]) <= 2048 or not 1 <= len(data["faces"]) <= 4000:
        raise ValueError("Modelo fora do orcamento de vertices ou faces")
    for p, n, b in data["vertices"]:
        if not 0 <= b < len(names) or max(map(abs, p)) >= 16:
            raise ValueError("Osso ou posicao de vertice invalida")
        mesh.verts.append((p, n, b))
    for a, b, c, color, flags in data["faces"]:
        if min(a,b,c) < 0 or max(a,b,c) >= len(mesh.verts):
            raise ValueError("Indice de triangulo invalido")
        mesh.faces.append((a, b, c, color, flags))
    if "texture" in data:
        w, h, content = data["texture"]
        if not (1 <= w <= 512 and 1 <= h <= 512) or len(data["uv"]) != len(mesh.verts):
            raise ValueError("Textura ou coordenadas invalidas")
        image = Image.frombytes("RGB", (w, h), base64.b64decode(content, validate=True))
        tex = texture565(image, repeat=(True, False), mipmaps=3)
        for i, uv in enumerate(data["uv"]):
            if uv is not None:
                mesh.uv[i] = uv
        for i, face in enumerate(mesh.faces):
            mapped = sum(v in mesh.uv for v in face[:3])
            if mapped == 3:
                mesh.textures[i] = tex
            elif mapped:
                raise ValueError("Triangulo parcialmente texturizado")
    # So cortar entre conjuntos de vertices disjuntos.
    faces = np.asarray([f[:3] for f in mesh.faces])
    end = np.maximum.accumulate(faces.max(axis=1)) + 1
    start = np.minimum.accumulate(faces.min(axis=1)[::-1])[::-1]
    mesh.cuts.extend((int(end[i]), i+1) for i in range(len(end)-1) if end[i] <= start[i+1])
    for name, (fps, loop, rows) in data["clips"].items():
        if not 1 <= fps <= 60 or not 2 <= len(rows) <= 3601 or any(len(r) != len(names)*3+3 for r in rows):
            raise ValueError(name + ": amostras invalidas")
        mesh.clips.append((name, fps, loop, list(sample(rows))))
    return mesh


def packed_key(plates, resolution, optimize_565=False, limit=None):
    """A chave cobre as matrizes, as duas imagens por vista e o codificador."""
    digest = hashlib.sha256(Path(packroom.__file__).read_bytes())
    digest.update(Path(__file__).read_bytes())
    digest.update(json.dumps([resolution,plates,optimize_565,limit,np.__version__,Image.__version__],sort_keys=True).encode())
    return digest.digest()


def fixed_room(source, cache, target, resolution=(704, 528), *, plates=None, sign_z=None, packed=None, optimize_565=False, limit=None):
    """A matriz pertence ao fundo. Zonas, nomes, portas e colisoes vem da cena.

    limit em bytes reduz a precisao da profundidade e o ruido da cor, por degraus,
    so nas salas que o excedem."""
    if plates is None:
        views = [json.loads((cache / f"{i}.json").read_text()) for i in range(len(source["views"]))]
        room = None
        depth = None
    else:
        views = plates["views"]
        room = {"views": views}
        depth = lambda i: read_depth(cache, i, resolution)
    if len(views) != len(source["views"]):
        raise ValueError(f"{cache.name}: refaca o bake das cameras")
    for i, (meta, opts) in enumerate(zip(views, source["views"])):
        for field in ("eye", "right", "up", "fwd", "focal"):
            if not np.allclose(meta[field], opts[field], atol=0.00001, rtol=0):
                raise ValueError(f"{cache.name}/{opts['name']}: {field} mudou, refaca o bake")
        if plates is not None:
            for suffix in ("png","depth"):
                file = cache / f"{i}.{suffix}"
                if hashlib.sha256(file.read_bytes()).hexdigest() != meta[suffix]:
                    raise ValueError(f"{file}: fundo alterado sem a matriz correspondente")
    if len(source["lights"]) > 6 or len(source["solids"]) > 96:
        raise ValueError(f"{cache.name}: excesso de luzes ou colisoes")
    # So o C3R1 e reutilizavel. Toda regra de sala continua vindo da cena atual.
    if plates is None:
        packed = None
    hit = False
    if packed is not None:
        key = packed_key(plates,resolution,optimize_565,limit)
        if packed.is_file():
            blob = packed.read_bytes()
            if len(blob)>64 and blob[:32]==key and hashlib.sha256(blob[64:]).digest()==blob[32:64]:
                target.write_bytes(blob[64:])
                hit = True
    if hit:
        info = {"views":[view_data(v) for v in views]}
    else:
        for step, dither in ((1,1),(2,1),(4,1),(4,.8),(4,.6),(4,.5)):
            info, size, _ = pack_room(cache, target, resolution, room=room, read_depth=depth,
                                      optimize_565=optimize_565, depth_step=step, dither=dither)
            if not limit or size <= limit:
                break
        else:
            raise ValueError(f"{cache.name}: {size} bytes excedem os {limit} da sala")
        if packed is not None:
            packed.parent.mkdir(parents=True,exist_ok=True)
            body = target.read_bytes()
            with tempfile.NamedTemporaryFile(dir=packed.parent,delete=False) as tmp:
                tmp.write(key+hashlib.sha256(body).digest()+body)
            Path(tmp.name).replace(packed)
    if len(info["views"]) != len(source["views"]):
        raise ValueError(f"{cache.name}: refaca o bake das cameras")
    for i, (view, opts) in enumerate(zip(info["views"], source["views"])):
        view.update(name=opts["name"], zone=opts["zone"])
        if sign_z is not None:
            z = depth(i) if depth else np.load(cache / f"{i}.npy")
            view["signs"] = door_signs(views[i], z, source["doors"], sign_z)
    for key in ("size", "ambient", "lights", "doors", "spots", "foes", "solids"):
        info[key] = source[key]
    return info


def read_depth(folder, index, resolution):
    w, h = resolution
    data = (folder / f"{index}.depth").read_bytes()
    if data.startswith(b"C3DZ"):
        try:
            stream = zlib.decompressobj()
            data = stream.decompress(data[4:], w*h*4+1)
            if not stream.eof or stream.unused_data or len(data) != w*h*4:
                raise ValueError(f"{folder.name}/{index}: mapa compactado invalido")
        except zlib.error as exc:
            raise ValueError(f"{folder.name}/{index}: mapa compactado invalido") from exc
    z = np.frombuffer(data, dtype="<f4")
    if z.size != w*h or not np.isfinite(z).all() or (z <= 0).any():
        raise ValueError(f"{folder.name}/{index}: profundidade invalida")
    return z.reshape(h,w)


def door_signs(view, depth, doors, height):
    """Projeta as duas extremidades de cada saida e evita sinalizar portas ocultas."""
    h,w = depth.shape
    axes = np.array([view["right"],view["up"],view["fwd"]])
    signs = []
    for i, door in enumerate(doors):
        points = np.array([(*door["at"], z) for z in (1.1, height)])
        u,v,z = ((points - view["eye"]) @ axes.T).T
        if z.min() <= .4:
            continue
        scale = w * view["focal"] / z
        x,y = w/2 + u*scale, h/2 - v*scale
        if np.minimum.reduce([x,w-x,y,h-y]).min() < 20:
            continue
        if (depth[y.astype(int),x.astype(int)] - z).min() >= -.04:
            signs.append([i,round(float(np.clip(65/scale[1],.55,1.45)),3)])
    return signs


def prepare_plates(source, dest, signature, resolution=(704,528), *, compress_depth=False):
    """Guarda o necessario para a previa e o C3R1 sem depender do cache do Blender."""
    w,h = resolution
    dest.mkdir(exist_ok=True,parents=True)
    views = []
    for i in range(len(json.loads((source/"room.json").read_text())["views"])):
        view = json.loads((source/f"{i}.json").read_text())
        z = np.load(source/f"{i}.npy")
        if z.shape!=(h,w) or np.isnan(z).any():
            raise ValueError(f"{source.name}/{i}: profundidade invalida")
        depth = np.where(z>0, np.minimum(z,99),99).astype("<f4").tobytes()
        if compress_depth:
            depth = b"C3DZ" + zlib.compress(depth, 6)
        for suffix, data in (("depth", depth), ("png", (source/f"{i}.png").read_bytes())):
            path = dest/f"{i}.{suffix}"
            if not path.is_file() or path.read_bytes()!=data:
                path.write_bytes(data)
            view[suffix] = hashlib.sha256(data).hexdigest()
        views.append(view)
    meta = json.dumps({"signature":signature, "views":views}, separators=(",",":"))
    path = dest/"c3d.json"
    if not path.is_file() or path.read_text()!=meta:
        path.write_text(meta)
