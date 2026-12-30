"""Link one fixed 3D level, Bullet and the translated Godot tree into APP1."""

import base64
import io
import json
import math
import os
import struct
import zlib
from pathlib import Path

from PIL import Image

from .. import build
from ..dynamics import lod
from . import hull_index, rig
from .ir import quote

HERE = Path(__file__).resolve().parent


def delta_model(model):
    """Reversible 16-bit differences within C3M mesh tables, before DEFLATE."""
    if len(model) < 8:
        raise ValueError("Cabeçalho C3M incompleto")
    magic, count = struct.unpack_from("<4sI", model)
    if magic not in (b"C3M1", b"C3M2") or count > (len(model) - 8) // 44:
        raise ValueError("Modelo C3M inválido")
    out = bytearray(model)
    for i in range(count):
        _, verts, faces, _, _, start, end = struct.unpack_from("<7I", model, 8 + 44 * i)
        uv = start + 12 * verts
        if start < 8 + 44 * count or uv > end or end + faces * 10 > len(model):
            raise ValueError("Tabelas de malha C3M inválidas")
        # Differences across repeated cells remove the world position.
        for pos, stride, n, fields in (
            (start, 12, verts, 3),
            (uv, 4, verts, 2),
            (end, 10, faces, 3),
        ):
            if stride == 4 and end - uv < 4 * verts:
                continue
            for row in range(n):
                base = pos + row * stride
                for field in range(fields):
                    at = base + 2 * field
                    if stride == 10 and field:
                        prev = base
                    elif row:
                        prev = at - stride
                    else:
                        continue
                    value = struct.unpack_from("<H", model, at)[0]
                    reference = struct.unpack_from("<H", model, prev)[0]
                    struct.pack_into("<H", out, at, (value - reference) & 65535)
    return bytes(out)


def dense_model(raw, fallback):
    """Try the host's optional libdeflate for large model blocks only."""
    import ctypes as ct
    from ctypes.util import find_library

    path = find_library("deflate")
    if not path:
        return fallback
    try:
        lib = ct.CDLL(path)
        allocate = lib.libdeflate_alloc_compressor
        compress = lib.libdeflate_deflate_compress
        free = lib.libdeflate_free_compressor
    except (OSError, AttributeError):
        return fallback
    allocate.argtypes = [ct.c_int]
    allocate.restype = ct.c_void_p
    compress.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t]
    compress.restype = ct.c_size_t
    free.argtypes = [ct.c_void_p]
    free.restype = None
    buf = ct.create_string_buffer(len(fallback))
    ptr = allocate(12)
    if not ptr:
        return fallback
    try:
        size = compress(ptr, raw, len(raw), buf, len(buf))
        if not size or size >= len(fallback):
            return fallback
        candidate = buf.raw[:size]
        if zlib.decompress(candidate, -15) != raw:
            return fallback
        print(f"APP1 libdeflate: economia de {len(fallback) - size} bytes")
        return candidate
    finally:
        free(ptr)


def deflate(raw):
    encoder = zlib.compressobj(9, wbits=-15)
    return encoder.compress(raw) + encoder.flush()


ASSET_PART = 128 * 1024


def packed(name, raw, dense=False, store=None):
    compressed = deflate(raw) if dense else build.compress_models(raw)
    if dense and name == "model" and len(raw) >= 65536:
        compressed = dense_model(raw, compressed)
    if not dense and len(compressed) >= len(raw):
        # Incompressible data (e.g. a blank 1x1 atlas) is a valid literal run.
        extra = len(raw) - 15
        length = (
            bytes([255]) * (extra // 255) + bytes([extra % 255]) if extra >= 0 else b""
        )
        compressed = bytes([min(len(raw), 15) << 4]) + length + raw
    print(f"APP1 {name}: {len(raw)} → {len(compressed)} bytes")
    if store is not None:
        offset = len(store)
        if offset + len(compressed) > 2 * ASSET_PART:
            raise ValueError("APP1: recursos comprimidos excedem os dois arquivos de 128 KiB.")
        store.extend(compressed)
        return (
            f"constexpr unsigned {name}Bytes={len(raw)};\n"
            f"constexpr C3DAsset {name}={{{offset}u,{len(compressed)}u,{zlib.crc32(compressed)}u}};\n"
        )
    lines = [
        ",".join(map(str, compressed[i : i + 64]))
        for i in range(0, len(compressed), 64)
    ]
    return (
        f"constexpr unsigned {name}Bytes={len(raw)};\nconst uint8_t {name}[]={{\n"
        + ",\n".join(lines)
        + "};\n"
    )


def bullet_damping(value, ticks):
    # build_native compiles Bullet with BT_USE_OLD_DAMPING_METHOD. It
    # already applies max(0, 1 - dt * coefficient), just like Godot.
    if not math.isfinite(value) or ticks <= 0:
        raise ValueError("Amortecimento ou frequência inválida")
    return max(0.0, value)


def reserve_instances(data, objects):
    """Allocate body indices and independently transformable mesh slots per PackedScene."""

    def walk(node):
        yield node
        for child in node.get("children", []):
            yield from walk(child)

    roots = data["scenes"].values()
    pools = [root for root in roots if root.get("rigid_template")]
    if not pools:
        return
    bodies = sum("body3" in n for root in roots for n in walk(root))
    limit = int(os.environ.get("C3D_APP_INSTANCES", "16"))
    if not 1 <= limit <= 32:
        raise ValueError("C3D_APP_INSTANCES deve estar entre 1 e 32")
    for root in pools:
        if root["type"] == "VehicleBody3D":
            raise ValueError("APP1: coloque o veículo na cena antes de exportar")
        children = list(walk(root))[1:]
        if any("body3" in c or c.get("live_camera") for c in children):
            raise ValueError(
                "APP1: a cena instanciável requer um único corpo rígido sem câmera"
            )
        slots = root["body3"]["meshes"]
        if slots and slots != list(range(slots[0], slots[0] + len(slots))):
            raise ValueError("APP1: malhas da instância devem ser contíguas")
        root["shifts"] = [0]
    for _ in range(1, limit):
        for root in pools:
            slots = root["body3"]["meshes"]
            if bodies >= 256 or len(objects) + len(slots) > 32:
                raise ValueError(
                    "APP1: excedeu 256 corpos ou malhas, reduza C3D_APP_INSTANCES"
                )
            root["shifts"].append(len(objects) - slots[0] if slots else 0)
            objects.extend(dict(objects[i]) for i in slots)
            bodies += 1
    print(
        f"APP1: {len(pools)} cenas instanciáveis × {limit}, {bodies} corpos, {len(objects)} malhas"
    )


def split_static_meshes(scenes):
    """Respect Bullet command 103's 4096-point buffer without splitting a face."""
    for root in scenes.values():
        for node in rig.walk(root):
            if node["type"] != "StaticBody3D" or "body3" not in node:
                continue
            parts = []
            for index, shape in enumerate(node["body3"]["shapes"]):
                points = shape.get("vertices", [])
                if shape["kind"] != 6 or len(points) <= 4096:
                    parts.append(shape)
                    continue
                if len(points) % 3:
                    raise ValueError(node["path"] + ": triângulo incompleto")
                # Keep one Godot shape ID and disabled flag for every batch.
                for start in range(0, len(points), 4095):
                    parts.append(dict(shape, vertices=points[start:start + 4095],
                                      index=shape.get("index", index)))
            if len(parts) > 32:
                raise ValueError(node["path"] + ": máximo de 32 formas após dividir malhas estáticas")
            node["body3"]["shapes"] = parts


def group_copies(data):
    """Share geometry while keeping visibility and animated poses per node."""
    objects = data["renderer"]["objects"]
    nodes = [n for root in data["scenes"].values() for n in rig.walk(root)]
    moving = {n["mesh_slot"] for n in nodes if n.get("mesh_motion") and "mesh_slot" in n}
    if not moving and len(objects) <= 31:
        return
    fixed = {slot for n in nodes for slot in n.get("body3", {}).get("meshes", [])}
    fixed.update(rig.slots(data))
    fixed.update(slot for n in nodes for slot in n.get("wheel_meshes", []))
    owners = {n["mesh_slot"]: n for n in nodes if "mesh_slot" in n}
    groups = {}
    for i, obj in enumerate(objects):
        owner = owners.get(i)
        if i in fixed or not owner or owner["type"] != "MeshInstance3D":
            continue
        if set(obj) != {"path", "at", "surfaces"} and i not in moving:
            continue
        # The offset baked into an object's origin must match the node's world position.
        x, y, z = owner["position"]
        if obj["at"] != [-z, -x, y]:
            continue
        if i not in moving and len(objects) <= 31:
            continue
        # A baked static mesh cannot alias a mesh in local coordinates.
        geometry = {k: v for k, v in obj.items() if k not in ("path", "at")}
        key = (i in moving, json.dumps(geometry, sort_keys=True, separators=(",", ":")))
        groups.setdefault(key, []).append(i)
    aliases = {slot: g[0] for g in groups.values() if len(g) > 1 or g[0] in moving for slot in g}
    if moving.difference(aliases):
        raise ValueError("APP1: malha animada incompatível com instâncias de geometria")
    if not aliases:
        return
    kept, mapping = [], {}
    for i, obj in enumerate(objects):
        first = aliases.get(i, i)
        if first == i:
            kept.append(obj)
            mapping[i] = len(kept) - 1
        else:
            mapping[i] = mapping[first]
    for n in nodes:
        if "mesh_slot" in n:
            n["mesh_slot"] = mapping[n["mesh_slot"]]
        if "wheel_meshes" in n:
            n["wheel_meshes"] = [mapping[v] for v in n["wheel_meshes"]]
        if "rig" in n:
            n["rig"]["slot"] = mapping[n["rig"]["slot"]]
        if "body3" in n:
            b = n["body3"]
            b["meshes"] = [mapping[v] for v in b["meshes"]]
    objects[:] = kept
    data["copy_slots"] = sorted({mapping[i] for i in aliases})
    data["copy_count"] = len(aliases)
    if moving:
        data["moving_copies"] = True
    print(f"APP1: {len(aliases)} instâncias, {len(moving)} animadas, malhas compartilhadas: {len(data['copy_slots'])}")


def renderer(data, work, *, preserve_faces=False, seams=False):
    from . import grid, lights, panels, terrain

    scene = data["renderer"]
    group_copies(data)
    large_grids = []
    for root in data["scenes"].values():
        grid.pack(root, scene["objects"], build.world.TRIANGLES, large_grids, preserve_faces, seams)
    scene.update(name="Spatial", moving_camera=True, game=True, compact_opaque=True)
    reserve_instances(data, scene["objects"])
    if lights.active(scene):
        if scene.get("moving_omni"):
            # Keep adjacent lamp slots for simultaneous instances of a
            # PackedScene, in the same order as the reserved body slots.
            lamps = scene["lights"]
            owners = {}
            for root in data["scenes"].values():
                for n in rig.walk(root):
                    if "light_slot" in n:
                        owners[n["light_slot"]] = (n, len(root.get("shifts", [0])))
            expanded = []
            for slot, lamp in enumerate(lamps):
                node, count = owners.get(slot, ({}, 1))
                node["light_slot"] = len(expanded)
                expanded.extend([lamp] * (count if node.get("body_lamp") else 1))
            scene["lights"] = expanded
        data["lamp_defaults"] = scene["lights"]
    illumination = lights.compile_lights(scene)
    # Reserve half the visible triangles for terrain before choosing regions.
    # Skinned actors use a smaller share so dense levels keep their draw distance.
    budget = build.world.TRIANGLES
    if large_grids:
        budget //= 6 if any(o.get("bones") for o in scene["objects"]) else 2
    characters = {
        child["rig"]["slot"]
        for root in data["scenes"].values()
        for body in rig.walk(root) if body["type"] == "CharacterBody3D"
        for child in rig.walk(body) if "rig" in child
    } if large_grids else set()
    details = lod.fit(scene, budget, characters=characters)
    if not large_grids:
        lod.bake_palettes(scene)
    refine = os.getenv("C3D_APP_PANELS", "1")
    if refine not in ("0", "1"):
        raise ValueError("C3D_APP_PANELS deve ser 0 ou 1")
    if "lamp_defaults" in data and refine == "1":
        added = panels.refine(scene["objects"], data["lamp_defaults"], budget)
        if added:
            print(f"APP1: +{added} triângulos para iluminação de painéis")
    if len(scene["objects"]) > 32:
        raise ValueError("APP1 aceita até 32 malhas visíveis")
    for k, tex in enumerate(scene.get("textures", [])):
        with Image.open(io.BytesIO(base64.b64decode(tex))) as im:
            if max(im.size) > 64:
                im.thumbnail((64, 64), Image.Resampling.LANCZOS)
                out = io.BytesIO()
                im.save(out, "PNG")
                scene["textures"][k] = base64.b64encode(out.getvalue()).decode()
    sectors = [] if large_grids else terrain.prepare(data, build.world.TRIANGLES)
    if sectors:
        scene["regions"] = sectors
    folder = work / "raster"
    folder.mkdir(exist_ok=True)
    for old in folder.glob("models*.bin"):
        old.unlink()
    if large_grids:
        if len(large_grids) > 1 or len(scene["objects"]) >= 32:
            raise ValueError("APP1: use um GridMap grande e até 31 malhas permanentes")
        node, cells = large_grids[0]
        node["grid_mask"] = 1 << len(scene["objects"])
        scene["regions"] = grid.regions(cells, scene["objects"], build.world.TRIANGLES, details)
        lod.bake_palettes(scene)
    # APP1 paints UI after core_frame and unpacks its model only once.
    scene["app1"] = True
    scene["canvas"] = (1, 1, 0)
    code = build.package(scene, folder)
    if "C3D_LZ4_BYTES" in code:
        raise ValueError("APP1: reduza as texturas e a geometria da cena")
    (work / "behaviors.inc").write_text(
        "\n".join(
            s for s in code.splitlines() if not s.startswith("#define C3D_CANVAS_")
        )
        + "\n"
    )
    model = b"".join(part.read_bytes() for part in sorted(folder.glob("models*.bin")))
    scale = int(os.environ.get("C3D_APP_SCALE", "2"))
    if scale not in (2, 4, 6, 8):
        raise ValueError("C3D_APP_SCALE deve ser 2, 4, 6 ou 8")
    retain = os.environ.get("C3D_APP_RETAIN_STRIPS", "1")
    if retain not in ("0", "1"):
        raise ValueError("C3D_APP_RETAIN_STRIPS deve ser 0 ou 1")
    prefix = "#define C3D_RETAIN_STRIPS\n" if scale == 2 and retain == "1" else ""
    if "copy_slots" in data:
        prefix += f"#define C3D_MESH_COPIES {data['copy_count']}\n"
        prefix += f"#define C3D_COPY_MASK {sum(1 << i for i in data['copy_slots'])}u\n"
        if data.get("moving_copies"):
            prefix += "#define C3D_MOVING_COPIES 1\n"
    slots = rig.slots(data)
    if any("particles" in n or "label3" in n for root in data["scenes"].values() for n in rig.walk(root)):
        prefix += "#define C3D_PROJECT_OVERLAY 1\n"
    if slots:
        prefix += f"#define C3D_GAME_RIG {len(slots)}\n"
        prefix += "constexpr int rigSlots[]={" + ",".join(map(str, slots)) + "};\n"
    if sectors:
        prefix += terrain.defines(sectors)
    if large_grids or sectors:
        prefix += f"#define C3D_GRID_FIRST {len(scene['objects'])}\n"
        # Keep independently moving rigid actors with their GridMap sector.
        # A following camera must never lose its CharacterBody3D.
        actors = sorted({
            child["rig"]["slot"]
            for root in data["scenes"].values()
            for body in rig.walk(root) if body["type"] == "RigidBody3D"
            for child in rig.walk(body) if "rig" in child
        })
        if actors:
            prefix += "#define C3D_GRID_ACTORS 1\n"
            prefix += "constexpr int gridActorSlots[]={" + ",".join(map(str, actors)) + "};\n"
    fast_paint = os.environ.get("C3D_APP_FAST_PAINT", "0")
    if fast_paint not in ("0", "1"):
        raise ValueError("C3D_APP_FAST_PAINT deve ser 0 ou 1")
    if fast_paint == "1":
        prefix += "#define C3D_FAST_PAINT\n"
    # A single decoder per binary. Pay for DEFLATE only when the model
    # alone covers its code size. Small scenes keep the faster LZ4 loader.
    codec = os.environ.get("C3D_APP_COMPRESSION", "auto")
    if codec not in ("auto", "lz4", "deflate"):
        raise ValueError("C3D_APP_COMPRESSION deve ser auto, lz4 ou deflate")
    dense = data["app_deflate"] = codec == "deflate" or (
        codec == "auto" and len(deflate(model)) + 2304 < len(build.compress_models(model))
    )
    if dense and len(model) >= 65536:
        delta = delta_model(model)
        if len(deflate(delta)) + 512 < len(deflate(model)):
            prefix += "#define C3D_DELTA_MODEL 1\n"
            model = delta
    print("APP1: " + ("DEFLATE" if dense else "LZ4"))
    prefix += f"#define APP_DEFLATE {int(dense)}\n"
    if "sd_store" in data:
        prefix += '#include "sd_asset.h"\n'
    (work / "model.inc").write_text(
        prefix + illumination + f"constexpr int rasterScale={scale};\n" + packed("model", model, dense, data.get("sd_store"))
    )
    split_static_meshes(data["scenes"])
    data["shape_streams"] = lod.pack_shapes(data["scenes"], min_points=1)


def palette_region(rgb, key):
    import numpy as np

    pixels = (rgb[:, :, 0] >> 3) << 11 | (rgb[:, :, 1] >> 2) << 5 | (rgb[:, :, 2] >> 3)
    visible = pixels != key
    colors, idx = np.unique(pixels[visible], return_inverse=True)
    if len(colors) > 15:
        # Spend all 15 colors on visible texels. Start with distant colors
        # so small highlights survive even beside large areas of flat ink.
        samples = Image.fromarray(rgb[visible].astype("uint8").reshape(1, -1, 3))
        reduced = samples.quantize(
            15, method=Image.Quantize.MAXCOVERAGE, kmeans=2, dither=Image.Dither.NONE
        )
        palette = np.asarray(reduced.getpalette(), dtype=np.uint16).reshape(-1, 3)
        colors = (
            (palette[:, 0] >> 3) << 11
            | (palette[:, 1] >> 2) << 5
            | (palette[:, 2] >> 3)
        )
        colors[colors == key] ^= 1  # a centroid must never become transparent
        idx = np.asarray(reduced)
    table = [key] + colors.tolist()
    indices = np.zeros_like(pixels, dtype=np.uint8)
    indices[visible] = idx.reshape(-1) + 1
    return table, indices


def atlas_block(atlas, key, rects=None, scale=1, dense=False, store=None):
    # Keep four-bit texels alongside the solver. When transparent overlays
    # share the atlas, select a separate palette once per image draw.
    import numpy as np

    with Image.open(atlas) as image:
        rgb = np.array(image.convert("RGB"), dtype=np.uint16)
    if rects:
        table = []
        indices = np.zeros(rgb.shape[:2], dtype=np.uint8)
        for rect in rects:
            x, y, w, h = (int(v * scale + .5) for v in rect)
            region = np.s_[y:y + max(h, 1), x:x + max(w, 1)]
            colors, indices[region] = palette_region(rgb[region], key)
            table.extend(colors + [key] * (16 - len(colors)))
    else:
        table, indices = palette_region(rgb, key)
    flat = indices.flatten()
    if len(flat) % 2:
        flat = np.append(flat, np.uint8(0))
    raw = (flat[::2] | (flat[1::2] << 4)).tobytes()
    return (
        "const uint16_t palette[]={"
        + ",".join(map(str, table))
        + "};\n"
        + packed("uiData", raw, dense, store)
    )


def area_masks(project, slots):
    """Narrow phase masks for static APP1 sensors with script-guarded signals."""
    full = (1 << 32) - 1
    masks = [full] * len(slots)
    functions = [fn for script in project.scripts for fn in script.functions]
    # Dynamic listeners and overlap readers can observe otherwise unused
    # contacts. The unoptimized path also handles runtime changes of script.
    for fn in functions:
        for _, _, args in fn.lines:
            method = args.get("function", args.get("method", "")).split(".")[-1]
            if method in {"connect", "get_overlapping_bodies", "has_overlapping_bodies",
                          "overlaps_body", "set_script"}:
                return masks
    for i, area in enumerate(slots):
        if area["type"] != "Area3D" or area.get("max_contacts_reported"):
            continue
        required = set()
        for event, _, method in area.get("links", []):
            if event not in ("body_entered", "body_exited"):
                continue
            # A name can have multiple implementations. Every candidate
            # must have a guard, and the sensor must keep their union.
            guards = {fn.guarded_argument() for fn in functions if fn.name == method}
            if not guards or not guards.issubset(project.ids):
                break
            required.update(guards)
        else:
            if required:
                for j, other in enumerate(slots):
                    if other["type"] == "RigidBody3D" and other.get("script") not in required:
                        masks[i] &= ~(1 << j)
    return masks


def spatial_metadata(rows):
    """Intern identical immutable flags and masks in large scene trees."""
    ids = {}
    indices = [ids.setdefault(row, len(ids)) for row in rows]
    # Even without casts or pooling a row takes 16 bytes. Keep direct
    # indexing when savings would not pay for the extra load and code.
    width = 1 if len(ids) <= 256 else 2
    if (len(rows) - len(ids)) * 16 <= len(rows) * width + 256:
        return "const SpatialMeta spatialMeta[]={" + ",".join(rows) + "};"
    return "\n".join([
        "const SpatialMeta spatialRows[]={" + ",".join(ids) + "};",
        f"constexpr uint{width*8}_t spatialIndex[]={{" + ",".join(map(str, indices)) + "};",
        "constexpr struct SpatialTable { const SpatialMeta &operator[](int i) const {"
        "return spatialRows[spatialIndex[i]];} } spatialMeta{};",
    ])


def assets(project, atlas):
    data = project.data
    dense = data.get("app_deflate", False)
    store = data.get("sd_store")
    lines = [
        atlas_block(atlas, data["key"], data["images"] if data.get("atlas_alpha") else None, data["scale"], dense, store),
        "const char engineLicense[]=" + quote(data.get("engine_license", "")) + ";",
    ]
    if "copy_slots" in data:
        lines.append(f"#define APP_COPY_MASK {sum(1 << i for i in data['copy_slots'])}u")
    lines.extend(rig.compile_graph(project, lambda name, raw, codec: packed(name, raw, codec, store), dense))
    if project.particles:
        from .particles import emitter_data
        lines.extend(emitter_data(project.defs))
    animated = set(rig.slots(data))
    raw = bytearray()
    offsets = []
    for stream in data["shape_streams"]:
        offsets.append(len(raw) // 4)
        raw.extend(struct.pack(f"<{len(stream)}i", *stream))
    if raw and len((deflate if dense else build.compress_models)(bytes(raw))) < len(raw):
        lines.append(packed("vertexData", bytes(raw), dense, store))
        lines.append("int32_t vertices[vertexDataBytes/4];")
        lines.append(
            "bool loadVertices(){return unpackBlock(vertexData,sizeof vertexData,reinterpret_cast<uint8_t*>(vertices),vertexDataBytes);}"
        )
    else:
        values = list(struct.unpack(f"<{len(raw) // 4}i", raw))
        lines.append(
            "const int32_t vertices[]={" + ",".join(map(str, values or [0])) + "};"
        )
        lines.append("bool loadVertices(){return true;}")
    pooled = any(n.get("rigid_template") for n in project.defs)
    if pooled:
        recycle = os.environ.get("C3D_APP_RECYCLE", "0")
        if recycle not in ("0", "1"):
            raise ValueError("C3D_APP_RECYCLE deve ser 0 ou 1")
        lines.append(f"constexpr bool recycleInstances={recycle};")
        if "C3D_APP_DESPAWN_Y" in os.environ:
            height = float(os.environ["C3D_APP_DESPAWN_Y"])
            if not math.isfinite(height) or abs(height) >= 32768:
                raise ValueError("C3D_APP_DESPAWN_Y fora do intervalo Q16.16")
            lines.append(f"#define DESPAWN_Y {height}f")
        print(
            "APP1: ao esgotar as instâncias, "
            + (
                "reciclar a mais antiga"
                if recycle == "1"
                else "interromper com erro 86"
            )
        )
    bodies = []
    slots = []
    shapes = []
    collider_bytes = bytearray()
    grid_boxes = False
    hulls = {}
    meta = ["{}"]
    ids = {id(n): i for i, n in enumerate(project.defs, 1)}

    def number(v):
        if not math.isfinite(v):
            raise ValueError("Número 3D inválido")
        return f"{float(v)}f"

    def vector(v):
        return "{" + ",".join(number(x) for x in v) + "}"

    if project.vehicles:
        wheels = []
        for i, n in enumerate(project.defs, 1):
            if n["type"] != "VehicleWheel3D":
                continue
            mask = sum(1 << slot for slot in n["wheel_meshes"])
            mount = ",".join(vector(n[k]) for k in ("mount", "mount_rotation", "direction", "axle"))
            wheels.append(f"{{{i},{mask}u,{mount}}}")
        lines.append(
            "constexpr struct WheelSpec {int def; unsigned meshes; Triple mount,rotation,direction,axle;} "
            "wheelDefs[]={" + (",".join(wheels) or "{}") + "};"
        )
    if project.mesh_scale:
        pivots = [[0, 0, 0] for _ in range(32)]
        for n in project.defs:
            if "mesh_pivot" in n and "mesh_slot" in n:
                pivots[n["mesh_slot"]] = n["mesh_pivot"]
        lines.append("constexpr Triple meshPivot[]={" + ",".join(map(vector, pivots)) + "};")
    if project.lamps:
        lamps = project.data["lamp_defaults"]
        indices = [0] + [n.get("light_slot", -1) + 1 for n in project.defs]
        shadows = sum(1 << i for i, lamp in enumerate(lamps) if lamp["shadow"])
        if "omni_range" in project.fields:
            moving = sum(1 << n["light_slot"] for n in project.defs if n.get("body_lamp"))
            lines.append(f"constexpr unsigned bodyLamps={moving}u;")
        lines += [
            f"constexpr int LAMP_COUNT={len(lamps)};",
            "constexpr uint8_t lampSlots[]={" + ",".join(map(str, indices)) + "};",
            "constexpr float lampDefaults[]={" + ",".join(number(lamp["power"]) for lamp in lamps) + "};",
            f"constexpr unsigned lampShadows={shadows}u;",
        ]
    auto_center = False
    for i, n in enumerate(project.defs, 1):
        b = n.get("body3")
        if n.get("link3") or n.get("vehicle") or n.get("vehicle3"):
            raise ValueError("APP1: nó físico ainda não suportado em " + n["path"])
        if b:
            static_grid = n["type"] == "GridMap" and b["kind"] == 0
            if len(bodies) >= 256 or (not static_grid and len(b["shapes"]) > 32):
                raise ValueError("APP1: máximo de 256 corpos e 32 formas por corpo")
            first = len(shapes)
            for index, s in enumerate(b["shapes"]):
                off = 0
                if static_grid and s["kind"] == 1:
                    off = 0x40000000 | s.get("cuts", 0)
                    grid_boxes = True
                count = 0
                if "stream" in s:
                    off = offsets[s["stream"]]
                    count = len(data["shape_streams"][s["stream"]]) // 3
                    if s["kind"] == 5:
                        hulls[off] = data["shape_streams"][s["stream"]]
                elif s.get("vertices") or s.get("plane"):
                    raise ValueError("APP1: forma sem buffer em " + n["path"])
                child = ids[id(n["children"][s["child"]])] if "child" in s else 0
                collider_bytes.extend(struct.pack(
                    "<5i9f", child, s["kind"], s.get("index", index), off,
                    count, *s["p"], *s["r"], *s["half"]
                ))
                shapes.append(
                    "{"
                    + ",".join(
                        [
                            str(child),
                            str(s["kind"]),
                            str(s.get("index", index)),
                            str(off),
                            str(count),
                            vector(s["p"]),
                            vector(s["r"]),
                            vector(s["half"]),
                        ]
                    )
                    + "}"
                )
            mask = sum(1 << v for v in b["meshes"] if v not in animated)
            locks = [
                "axis_lock_" + t + "_" + a for t in ("linear", "angular") for a in "xyz"
            ]
            mass_flags = sum(
                int(n.get(k, False)) << (j + 3) for j, k in enumerate(locks)
            )
            mass_flags |= (
                int(n.get("center_of_mass_mode", 0))
                | int(b.get("lock_rotation", False)) * 2
                | int(b.get("ccd", False)) * 4
            )
            if n["type"] in ("RigidBody3D", "VehicleBody3D") and not (mass_flags & 1):
                auto_center |= any(any(s["p"]) for s in b["shapes"])
            for shift in n.get("shifts", [0]):
                slots.append(n)
                bodies.append(
                    "{"
                    + ",".join(
                        [
                            str(i),
                            str(1 if n.get("type") in ("RigidBody3D", "VehicleBody3D") else b["kind"]),
                            str(first),
                            str(len(shapes) - first),
                            str(mask << shift) + "u",
                            number(b.get("mass", 1)),
                            number(b.get("friction", 1)),
                            number(b.get("bounce", 0)),
                            number(0 if n.get("custom_integrator") else b.get("gravity_scale", 1)),
                            number(
                                bullet_damping(
                                    0 if n.get("custom_integrator") else b.get("linear_damp", 0), data["clock"]["ticks"]
                                )
                            ),
                            number(
                                bullet_damping(
                                    0 if n.get("custom_integrator") else b.get("angular_damp", 0), data["clock"]["ticks"]
                                )
                            ),
                            vector(b["gravity"]),
                            str(int(b.get("ccd", False))),
                            str(int(b.get("lock_rotation", False))),
                            str(int(b.get("can_sleep", True))),
                            str(
                                int(
                                    n.get("monitoring", False)
                                    or n.get("contact_monitor", False)
                                )
                            ),
                            str(n.get("max_contacts_reported", 0)),
                            str(mass_flags),
                            vector(n.get("center_of_mass", [0] * 3)),
                            vector(n.get("inertia", [0] * 3)),
                            *([str(shift)] if pooled else []),
                        ]
                    )
                    + "}"
                )
        flags = (
            int(n.get("collide_with_bodies", True))
            + 2 * int(n.get("collide_with_areas", False))
            + 4 * int(n.get("hit_from_inside", False))
            + 8 * int(n.get("hit_back_faces", True))
        )
        cast = n.get("cast", {})
        meta.append(
            "{"
            + ",".join(
                map(
                    str,
                    [
                        str(
                            n.get(
                                "grid_mask",
                                1 << n["mesh_slot"] if "mesh_slot" in n else 0,
                            )
                        )
                        + "u",
                        int(n.get("live_camera", False)),
                        int(n.get("exclude_parent", False)),
                        flags,
                        *(
                            [
                                cast.get("kind", -1),
                                vector(cast.get("half", [0] * 3)),
                                number(n.get("margin", 0)),
                            ]
                            if "ShapeCast3D" in project.kinds
                            else []
                        ),
                        *([int(bool(n.get("rigid_template")))] if pooled else []),
                    ],
                )
            )
            + "}"
        )
    if len(slots) > 256:
        raise ValueError("APP1: máximo de 256 corpos, incluindo instâncias")
    guards = os.environ.get("C3D_AREA_GUARDS", "1")
    if guards not in ("0", "1"):
        raise ValueError("C3D_AREA_GUARDS deve ser 0 ou 1")
    if guards == "1":
        masks = area_masks(project, slots)
        skipped = sum(32 - mask.bit_count() for mask in masks)
        if skipped:
            print(f"APP1: {skipped} pares de Area3D com sinais filtrados por tipo")
            lines.append("#define WITH_AREA_GUARDS 1")
            lines.append("constexpr unsigned areaMasks[]={" + ",".join(f"{v}u" for v in masks) + "};")
    if auto_center:
        lines.append("#define WITH_AUTO_CENTER 1")
    if grid_boxes:
        lines.append("#define WITH_GRID_BOXES 1")
    # A grid may have thousands of static shapes but very few distinct
    # dimensions and orientations. Reuse the existing model decoder at boot.
    if len(shapes) >= 64:
        lines.extend([
            packed("colliderData", bytes(collider_bytes), dense, store),
            f"Collider colliders[{len(shapes)}];",
            'static_assert(sizeof(colliders)==colliderDataBytes);',
            "bool loadColliders(){return unpackBlock(colliderData,sizeof colliderData,"
            "reinterpret_cast<uint8_t*>(colliders),colliderDataBytes);}",
        ])
    else:
        lines.extend([
            "const Collider colliders[]={" + ",".join(shapes + ["{}"]) + "};",
            "bool loadColliders(){return true;}",
        ])
    lines += [
        hull_index.source(hulls),
        spatial_metadata(meta),
        "const BodyDef bodies[]={" + ",".join(bodies + ["{}"]) + "};",
    ]
    return "\n".join(lines)


def host_objects():
    from ..dynamics import build_native

    _, _, objects = build_native.compile_sources(["bullet"], host=True)
    return [obj for obj in objects if not obj.name.startswith("host-")]


def link(source, include, target, *, bullet_kib=None, profile_steps=False):
    from ..dynamics import build_native

    if bullet_kib is None:
        bullet_kib = int(os.environ.get("C3D_APP_BULLET_KIB", "1536"))
    # The diagnostic wraps the same generated app.cpp in profile.cpp.
    indexed = "#define WITH_HULL_INDEX 1" in (source.parent / "app.cpp").read_text().splitlines()
    # Keep the physics index when the extra geometry code alone would put
    # a previously exportable game over the limit. Never hide other errors.
    compact = False
    while True:
        try:
            return _link(source, include, target, bullet_kib, profile_steps, indexed,
                         compact=compact)
        except build_native.AppSizeError:
            if not compact and "#define C3D_FAST_PAINT" in (source.parent / "model.inc").read_text().splitlines():
                print("APP1 excedeu 512 KiB. Recompilando com geometria compacta.")
                compact = True
            elif indexed and "C3D_HULL_INDEX" not in os.environ:
                print("APP1 excedeu 512 KiB. Recompilando sem o índice convexo.")
                indexed = False
            else:
                raise


def _link(source, include, target, bullet_kib, profile_steps, indexed, *, compact=False):
    import subprocess

    from ..dynamics import build_native

    # A diagnostic may be linked in another process without the project env.
    defines = (source.parent / "app.cpp").read_text().splitlines()
    lto = "#define COMPACT_RUNTIME 1" in defines
    sdk, tc, objects = build_native.compile_sources(
        ["bullet"], bullet_kib=bullet_kib, profile_steps=profile_steps, hull_index=indexed, lto=lto,
        vehicles="#define WITH_VEHICLES 1" in defines,
    )
    work = source.parent
    optimization = os.environ.get("C3D_APP_OPT", "s")
    if optimization not in ("s", "2", "3"):
        raise ValueError("C3D_APP_OPT deve ser s, 2 ou 3")
    for src in (source, HERE / "raster.cpp"):
        obj = work / (src.stem + ".o")
        subprocess.run(
            [
                tc["g++"],
                *sdk.COMMON_FLAGS,
                *sdk.CXX_FLAGS,
                *sdk.RV_FLAGS,
                "-march="
                + (
                    sdk.RV_S31
                    if src.name == "raster.cpp"
                    else build_native.scalar_arch(sdk)
                ),
                "-std=c++17",
                "-O" + optimization,
                *(["-flto=auto", "-fno-devirtualize-speculatively"] if lto else []),
                *(["-DC3D_PROFILE_STEPS"] if profile_steps and src == source else []),
                *([] if indexed else ["-DC3D_SKIP_HULL_INDEX"]),
                *(["-DC3D_COMPACT_GEOMETRY"] if compact else []),
                "-fwrapv",
                "-fno-math-errno",
                "-fsingle-precision-constant",
                "-ffunction-sections",
                "-fdata-sections",
                "-falign-functions=4",
                "-fstack-usage",
                "-I",
                work,
                "-I",
                HERE,
                "-I",
                include,
                "-c",
                src,
                "-o",
                obj,
            ],
            check=True,
        )
        objects.append(obj)
    build_native.link_module(["bullet"], target, sdk, tc, objects, app=True, lto=lto)
