"""Malhas estaticas com Visibility Range. A selecao depende da camera, nao do jogador."""
import json
import math

TRIANGLES = 5000
SLOTS = 24


def compact_opaque(mesh):
    """Remove identical opaque submissions without changing split or normals."""
    if mesh.textures:
        # Textured triangles consume a bounded mapping pool. Removing one
        # could change the fallback chosen for unrelated faces.
        return 0
    (vertex, split), = mesh.cuts
    left, right = mesh.faces[:split], mesh.faces[split:]
    # The last writer wins ties at equal depth, including when another
    # material on the same plane separates two otherwise identical faces.
    def unique(faces):
        return list(reversed(dict.fromkeys(reversed(faces))))

    before = len(mesh.faces)
    left = unique(left)
    mesh.cuts = [(vertex, len(left))]
    mesh.faces = left + unique(right)
    return before - len(mesh.faces)


def split_mesh(mesh, mid):
    """Separar ate uma superficie unica, duplicando so a fronteira entre nucleos."""
    left = sorted({v for f in mesh.faces[:mid] for v in f[:3]})
    right = sorted({v for f in mesh.faces[mid:] for v in f[:3]})
    order = left + right
    if len(order) > 2048:
        raise ValueError("Divida a superficie em partes menores para repartir os vertices entre nucleos.")
    for start, part, indices in ((0, left, range(mid)), (len(left), right, range(mid, len(mesh.faces)))):
        ids = {v: i for i, v in enumerate(part, start)}
        for i in indices:
            a, b, c, *rest = mesh.faces[i]
            mesh.faces[i] = (ids[a], ids[b], ids[c], *rest)
    mesh.verts = [mesh.verts[i] for i in order]
    mesh.colors = {i: mesh.colors[k] for i, k in enumerate(order) if k in mesh.colors}
    mesh.uv = {i: mesh.uv[k] for i, k in enumerate(order) if k in mesh.uv}
    mesh.cuts = [(len(left), mid)]


def peak(entries):
    # Projetar as esferas no plano horizontal (conservador para qualquer altura).
    # Com custos positivos existe um maximo na borda de algum disco. Varrer
    # os arcos cobertos pelos demais, incluindo tangencias. O(n² log n).
    circles = []
    for item, mesh in entries:
        x, y, _ = item["center"]
        n = len(mesh.faces)
        circles.append((x, y, item["end"] + 0.003, (1, n, n//2, n-n//2)))
    maxima = [0]*4
    for x, y, r, _ in circles:
        total, edges = [0]*4, []
        for a, b, radius, cost in circles:
            d = math.hypot(a-x, b-y)
            if d + r <= radius:
                covered = True
            elif d > r + radius or d + radius < r:
                continue
            else:
                angle = math.atan2(b-y, a-x)
                cosine = (d*d + r*r - radius*radius) / (2*d*r)
                half = math.acos(max(-1, min(1, cosine))) + 1e-9
                start, end = (angle-half) % math.tau, (angle+half) % math.tau
                covered = start > end
                edges.extend([(start, -1, cost), (end, 1, cost)])
            if covered:
                for i in range(4):
                    total[i] += cost[i]
        for i in range(4):
            maxima[i] = max(maxima[i], total[i])
        for _, sign, cost in sorted(edges):
            for i in range(4):
                total[i] -= sign * cost[i]
                maxima[i] = max(maxima[i], total[i])
    return maxima


def prepare(items, models, prefix, convert):
    unique, entries, table = {}, [], []
    if len(items) > 1024:
        raise ValueError("Use ate 1024 instancias com Visibility Range por cena.")
    for item in items:
        if not 0 < item["end"] <= 10000 or any(abs(v) > 10000 for v in item["center"]):
            raise ValueError(item["path"] + ": Visibility Range ou posicao invalida")
        key = json.dumps(item["surfaces"], sort_keys=True)
        if key not in unique:
            name = f"{prefix}r{len(unique)}"
            model = convert(item)
            # O pivo do autor pode ficar longe da ilha. Centralizar a esfera
            # de recorte na caixa real dos vertices, mantendo o centro de
            # Visibility Range independente e a grade de pontos do C3M1.
            axes = zip(*(v[0] for v in model.verts))
            offset = tuple(round((min(axis)+max(axis))*1024)/2048 for axis in axes)
            model.verts = [(p-offset, normal, bone) for p,normal,bone in model.verts]
            split_mesh(model, len(model.faces)//2)
            models[name] = model
            unique[key] = name, offset
        name, offset = unique[key]
        entries.append((item, models[name]))
        position = [x + y * item.get("scale", 1) for x, y in zip(item["at"], offset)]
        table.append((name, *position, *item["center"], item["end"]**2))
    return table, peak(entries), sum(len(m.faces) for _, m in entries)


def selection(table, first, index):
    if not table:
        return []

    def row(name, x, y, z, a, b, c, squared):
        values = (x, y, z, a, b, c, squared)
        if not all(math.isfinite(v) and abs(v) <= 1e9 for v in values):
            raise ValueError("Visibility Range ou posicao invalida")
        coords = [repr(float(v))+"f" for v in values]
        return "{%d,{%s},{%s},%s}," % (index[name]["id"], ",".join(coords[:3]), ",".join(coords[3:6]), coords[6])

    return ["static constexpr GDRegion regions[] = {", *(row(*item) for item in table),
            "};", f"if (!selectRegions(scratch, {first}, regions)) return 0;"]
