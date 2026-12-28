"""Converte trilhas glTF para poses rigidas. Nenhuma dependencia na placa."""
import math

import numpy as np


def _sample(times, values, tangents, t):
    i = times.searchsorted(t, side="right")
    if not i:
        return values[0]
    if i == len(times):
        return values[-1]
    dt = times[i] - times[i-1]
    u = (t - times[i-1]) / dt
    a, b = values[i-1], values[i]
    if tangents is not None:
        # Hermite: derivadas por segundo. Preservar sinais e magnitudes das
        # tangentes, inclusive para rotacao. _rotation normaliza o resultado.
        outgoing, incoming = tangents[i-1,2], tangents[i,0]
        return (a + (b-a)*(u*u*(3-2*u)) +
                dt*u*(1-u)*((1-u)*outgoing - u*incoming))
    if len(a) == 4:
        # SLERP pelo arco curto. q e -q representam a mesma orientacao.
        dot = a @ b
        if dot < 0:
            b, dot = -b, -dot
        if dot < .9995:
            angle = math.acos(dot)
            return (a * math.sin((1-u)*angle) + b * math.sin(u*angle)) / math.sin(angle)
    return a + (b-a)*u


def _rotation(q):
    length = np.linalg.norm(q)
    if length < 1e-8:
        raise ValueError("Quaternion nulo na amostra da animacao")
    x, y, z, w = q / length
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def _angles(r, previous):
    # Inverso de Rz * Ry * Rx. Escolher a representacao mais perto da
    # amostra anterior evita meia volta espuria ao cruzar +/-90 graus.
    c = math.hypot(r[0, 0], r[1, 0])
    y = math.atan2(-r[2, 0], c)
    if c < 1e-6:
        x = previous[0]
        z = math.atan2(-r[0, 1], r[1, 1]) + (x if y > 0 else -x)
    else:
        x, z = math.atan2(r[2, 1], r[2, 2]), math.atan2(r[1, 0], r[0, 0])
    options = np.array([[x, y, z], [x+math.pi, math.pi-y, z+math.pi]])
    delta = (options - previous + math.pi) % math.tau - math.pi
    return previous + delta[np.argmin(np.sum(delta**2, axis=1))]


def import_clips(mesh, doc, read, node_id, fps, axes):
    if type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError("animation_fps deve ser inteiro de 1 a 120")
    nodes = doc["nodes"]
    node = nodes[node_id]
    if "skin" in node:
        skin = doc["skins"][node["skin"]]
        ids = skin["joints"]
        names = {i: nodes[i]["name"] for i in ids}
        inverse = read(skin["inverseBindMatrices"], "MAT4").reshape(-1, 4, 4).transpose(0, 2, 1)
        bind = dict(zip(ids, np.linalg.inv(inverse)))
    else:
        names, bind = {node_id: "raiz"}, {node_id: np.eye(4)}
    parent = {child: i for i, n in enumerate(nodes) for child in n.get("children", [])}
    root = next(i for i in names if names[i] == mesh.names[0])
    # C3M1 guarda pivos no mundo e eixos paralelos em repouso. Remover
    # a orientacao de bind do filho e repor a do pai em cada trilha.
    for i, m in bind.items():
        r = m[:3, :3]
        if ("matrix" in nodes[i] or not np.allclose(nodes[i].get("scale", [1]*3), 1)
                or not np.allclose(r.T @ r, np.eye(3), atol=1e-5) or np.linalg.det(r) < 0):
            raise ValueError("Aplique escala e use juntas rigidas em TRS")
    for i in (root, node_id):
        seen = set()
        while i in parent:
            i = parent[i]
            if i in seen or any(k in nodes[i] for k in ("matrix", "translation", "rotation", "scale")):
                raise ValueError("Aplique as transformacoes ancestrais da raiz e da malha")
            seen.add(i)

    for number, animation in enumerate(doc.get("animations", [])):
        name = animation.get("name") or f"clip_{number}"
        tracks = {}
        for channel in animation["channels"]:
            target = channel["target"]
            i, path = target.get("node"), target["path"]
            sampler = animation["samplers"][channel["sampler"]]
            mode = sampler.get("interpolation", "LINEAR")
            if (i not in names or (i, path) in tracks or mode not in ("LINEAR", "CUBICSPLINE")
                    or not (path == "rotation" or (path == "translation" and i == root))):
                raise ValueError(f"{name}: use LINEAR ou CUBICSPLINE, rotacao de junta ou translacao da raiz")
            times = read(sampler["input"], "SCALAR").ravel()
            values = read(sampler["output"], "VEC4" if path == "rotation" else "VEC3")
            cubic = mode == "CUBICSPLINE"
            if (times.dtype.kind != "f" or values.dtype.kind != "f" or (cubic and len(times) < 2)
                    or len(times) * (3 if cubic else 1) != len(values)
                    or times[0] < 0 or np.any(np.diff(times) <= 0)):
                raise ValueError(f"{name}: tempos ou valores invalidos")
            values = values.astype(float)
            tangents = None
            if cubic:
                tangents = values.reshape(len(times), 3, -1)
                values = tangents[:,1]
            if path == "rotation":
                lengths = np.linalg.norm(values, axis=1)
                if np.any(lengths < 1e-8):
                    raise ValueError(f"{name}: quaternion nulo")
                values /= lengths[:, None]
            tracks[i, path] = times.astype(float), values, tangents
        seconds = max((track[0][-1] for track in tracks.values()), default=0)
        if not 0 < seconds <= 65534 / fps:
            raise ValueError(f"{name}: duracao invalida ou acima de 65535 amostras")
        previous = {i: np.zeros(3) for i in names}

        def pose(fraction):
            angles, offset = {}, (0, 0, 0)
            for (joint, path), track in tracks.items():
                v = _sample(*track, fraction * seconds)
                if path == "translation":
                    offset = axes @ (v - bind[root][:3, 3])
                else:
                    r = _rotation(v) @ bind[joint][:3, :3].T
                    if joint != root:
                        r = bind[parent[joint]][:3, :3] @ r
                    previous[joint] = _angles(axes @ r @ axes.T, previous[joint])
                    angles[names[joint]] = np.degrees(previous[joint])
            return angles, offset

        mesh.clip(name, seconds, pose, loop=False, fps=fps)
