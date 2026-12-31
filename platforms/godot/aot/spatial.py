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
from . import cubemap, hull_index, rig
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


def packed(name, raw, dense=False, store=None, *, embed_overflow=False):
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
    if embed_overflow and store is not None and len(store) + len(compressed) > 2 * ASSET_PART:
        print(f"APP1: {name} incorporado ao módulo para caber nos dois arquivos de recursos")
        store = None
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
            if (node["type"] != "StaticBody3D" and not node["type"].startswith("CSG")) or "body3" not in node:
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
                                      index=shape.get("index", index), first_face=start // 3))
            # Large static compounds resolve disabled owners at attachment.
            # They do not use the 32-bit per-frame mask of dynamic bodies.
            if len(parts) > 16384:
                raise ValueError(node["path"] + ": máximo de 16384 formas após dividir malhas estáticas")
            node["body3"]["shapes"] = parts


def remap_slots(nodes, mapping):
    """Update references to raster objects after merging or sectorizing meshes."""
    for n in nodes:
        if "grid_mask" in n:
            n["grid_mask"] = sum(1 << dest for src, dest in mapping.items() if n["grid_mask"] & (1 << src))
        if "mesh_slot" in n:
            n["mesh_slot"] = mapping[n["mesh_slot"]]
        if "wheel_meshes" in n:
            n["wheel_meshes"] = [mapping[v] for v in n["wheel_meshes"]]
        if "rig" in n:
            n["rig"]["slot"] = mapping[n["rig"]["slot"]]
        if "body3" in n:
            b = n["body3"]
            if "shifts" in n and b["meshes"]:
                base = b["meshes"][0]
                n["shifts"] = [mapping[base + shift] - mapping[base] for shift in n["shifts"]]
            b["meshes"] = [mapping[v] for v in b["meshes"]]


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
        if set(obj) - {"layers", "center", "end", "metal"} != {"path", "at", "surfaces"} and i not in moving:
            continue
        # The offset baked into an object's origin must match the node's world position.
        x, y, z = owner["position"]
        if obj["at"] != [-z, -x, y]:
            continue
        if i not in moving and len(objects) <= 31:
            continue
        # A baked static mesh cannot alias a mesh in local coordinates.
        geometry = {k: v for k, v in obj.items() if k not in ("path", "at", "center", "end")}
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
            kept.append({k: v for k, v in obj.items() if k not in ("center", "end")} if i in aliases else obj)
            mapping[i] = len(kept) - 1
        else:
            mapping[i] = mapping[first]
    remap_slots(nodes, mapping)
    objects[:] = kept
    data["copy_slots"] = sorted({mapping[i] for i in aliases})
    data["copy_count"] = len(aliases)
    if moving:
        data["moving_copies"] = True
    print(f"APP1: {len(aliases)} instâncias, {len(moving)} animadas, malhas compartilhadas: {len(data['copy_slots'])}")


def initial_view(data, scene):
    """The rasterizer needs one lens. bindSubtree/openWorld supply live pose and FOV."""
    cameras = scene["cameras"]
    if len(cameras) < 2:
        return scene
    if data.get("composition") and all(c.get("script") for c in cameras):
        counts = [sum(bool(n.get("live_camera")) for n in rig.walk(root))
                  for root in data["scenes"].values()]
        if max(counts, default=0) > 1 or sum(counts) != len(cameras):
            raise ValueError("APP1: use uma Camera3D dinâmica por cena instanciável")
        objects = scene["objects"] + scene.get("regions", [])
        # All lenses are validated, then WITH_LIVE_FOV applies the active one.
        for cam in cameras:
            build.camera_options([cam], objects)
        return dict(scene, cameras=cameras[:1])
    counts = [sum(bool(n.get("live_camera") or n.get("fixed_camera")) for n in rig.walk(root))
              for root in data["scenes"].values()]
    if max(counts, default=0) <= 1 and sum(counts) == len(cameras):
        return dict(scene, cameras=cameras[:1])
    return scene


def renderer(data, work, *, preserve_faces=False, seams=False):
    from .. import bundle
    from . import grid, lights, panels, terrain

    scene = data["renderer"]
    triangle_budget = int(os.getenv("C3D_APP_TRIANGLES", build.world.TRIANGLES))
    if triangle_budget not in range(5000, 16001, 2):
        raise ValueError("C3D_APP_TRIANGLES deve ser par entre 5000 e 16000")
    scene["triangle_budget"] = triangle_budget
    nodes = [n for root in data["scenes"].values() for n in rig.walk(root)]
    probes = [n["probe"] for n in nodes if n.get("probe")]
    if not probes and not (scene.get("environment") or {}).get("cubemap"):
        for obj in scene["objects"]:
            obj.pop("metal", None)
    group_copies(data)
    large_grids = []
    for root in data["scenes"].values():
        grid.pack(root, scene["objects"], triangle_budget, large_grids, preserve_faces, seams)
    scene.update(name="Spatial", moving_camera=True, game=True, compact_opaque=True)
    reserve_instances(data, scene["objects"])
    if lights.active(scene):
        # The APP1 lamp table has 32 indexed slots. Reordering or truncating
        # it to the legacy six would break the exported Node3D slot numbers.
        scene["native_lamps"] = True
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
    # Reserve half the visible triangles for terrain before choosing regions.
    # Skinned actors use a smaller share so dense levels keep their draw distance.
    budget = triangle_budget
    if large_grids:
        budget //= 6 if any(o.get("bones") for o in scene["objects"]) else 2
    characters = {
        child["rig"]["slot"]
        for root in data["scenes"].values()
        for body in rig.walk(root) if body["type"] == "CharacterBody3D"
        for child in rig.walk(body) if "rig" in child
    } if large_grids else set()
    # The terrain selector limits simultaneous geometry separately. A
    # larger scene can spend part of the budget again on distant sectors.
    static = [] if large_grids else terrain.static_slots(data)
    if triangle_budget > build.world.TRIANGLES and static:
        budget += budget // 2
    has_sway = any(o.get("sway") for o in scene["objects"])
    if has_sway:
        non_sway = [o for o in scene["objects"] if not o.get("sway")]
        tmp_scene = dict(scene, objects=non_sway)
        details = lod.fit(tmp_scene, budget, characters=characters, terrain_slots=static)
        it = iter(tmp_scene["objects"])
        scene["objects"] = [o if o.get("sway") else next(it) for o in scene["objects"]]
    else:
        details = lod.fit(scene, budget, characters=characters, terrain_slots=static)
    if not large_grids:
        lod.bake_palettes(scene)
    refine = os.getenv("C3D_APP_PANELS", "1")
    if refine not in ("0", "1"):
        raise ValueError("C3D_APP_PANELS deve ser 0 ou 1")
    if "lamp_defaults" in data and refine == "1":
        added = panels.refine(scene["objects"], data["lamp_defaults"], budget)
        if added:
            print(f"APP1: +{added} triângulos para iluminação de painéis")
    for k, tex in enumerate(scene.get("textures", [])):
        with Image.open(io.BytesIO(base64.b64decode(tex))) as im:
            if max(im.size) > 64:
                im.thumbnail((64, 64), Image.Resampling.LANCZOS)
                out = io.BytesIO()
                im.save(out, "PNG")
                scene["textures"][k] = base64.b64encode(out.getvalue()).decode()
    sectors = [] if large_grids else terrain.prepare(data, triangle_budget)
    # Sector packing removes static objects and remaps the permanent slots.
    max_slots = 32 if large_grids or sectors else 64
    if len(scene["objects"]) > max_slots:
        raise ValueError(f"APP1 aceita até {max_slots} malhas visíveis")
    if len(scene["objects"]) > 32:
        data["wide_meshes"] = True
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
        scene["regions"] = grid.regions(cells, scene["objects"], triangle_budget, details)
        lod.bake_palettes(scene)
    has_ocean = bool(scene.get("ocean"))
    has_atmosphere = any("c3d_atmosphere" in n for root in data["scenes"].values() for n in rig.walk(root))
    all_profiles = []
    if has_atmosphere:
        for root in data["scenes"].values():
            scene_nodes = list(rig.walk(root))
            by_path = {n["path"]: n for n in scene_nodes}
            scene_has_ocean = any(n.get("c3d_ocean") for n in scene_nodes)
            for n in scene_nodes:
                atm = n.get("c3d_atmosphere")
                if not atm:
                    continue
                lamp_node = by_path.get(atm.get("lamp", ""))
                lamp_slot = 0
                if lamp_node:
                    if lamp_node.get("body3", {}).get("meshes"):
                        lamp_slot = lamp_node["body3"]["meshes"][0]
                    elif "mesh_slot" in lamp_node:
                        lamp_slot = lamp_node["mesh_slot"]
                caster_list = []
                for cpath in atm.get("casters", ()):
                    cnode = by_path.get(cpath)
                    if cnode and "mesh_slot" in cnode:
                        slot = cnode["mesh_slot"]
                        water = bool(cnode.get("meta", {}).get("c3d_buoyancy"))
                        caster_list.append((slot, scene["objects"][slot]["surfaces"], water))
                shapes = list(bundle.profiles({"profiles": caster_list}))
                atm["lamp_slot"] = lamp_slot
                atm["profile_start"] = len(all_profiles)
                atm["profile_count"] = len(shapes)
                atm["flat"] = scene_has_ocean
                rgba = int(atm.get("color", 0xffffffff))
                atm["color565"] = ((rgba >> 16) & 0xf800) | ((rgba >> 13) & 0x7e0) | ((rgba >> 11) & 31)
                all_profiles.extend(shapes)
        scene["app_atmosphere"] = True
    has_static_layer = False
    if not large_grids and not sectors:
        for root in data["scenes"].values():
            scene_nodes = list(rig.walk(root))
            if any(n.get("fixed_camera") for n in scene_nodes) and not any(n.get("c3d_ocean") for n in scene_nodes):
                if any(n.get("c3d_sway") for n in scene_nodes):
                    for n in scene_nodes:
                        if (n["type"] == "MeshInstance3D" and "mesh_slot" in n
                                and not n.get("live_mesh") and not n.get("c3d_sway")
                                and not n.get("mesh_motion")):
                            n["static_layer"] = True
                            has_static_layer = True
    if has_static_layer:
        data["app_static_layer"] = True
    # Contact shadows and gloss use the final slots after terrain compaction.
    scenery = cubemap.capture_objects(scene, nodes, data.get("copy_slots", []))
    cube_prefix, cube_bytes = cubemap.bake(scene, probes, scenery)
    illumination = lights.compile_lights(scene)
    # APP1 paints UI after core_frame and unpacks its model only once.
    scene["app1"] = True
    scene["canvas"] = (1, 1, 0)
    code = build.package(initial_view(data, scene), folder)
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
    prefix = "#define C3D_MAX_WIDTH 512\n#define C3D_MAX_HEIGHT 300\n"
    if scale == 2 and retain == "1" and not (has_ocean or has_sway or has_static_layer):
        prefix += "#define C3D_RETAIN_STRIPS\n"
    if has_ocean:
        prefix += f"#define C3D_OCEAN\n#define C3D_OCEAN_TRIS {triangle_budget}\n"
    if has_sway:
        prefix += f"#define C3D_SWAY_TRIS {triangle_budget}\n"
    if has_static_layer:
        prefix += "#define C3D_STATIC_LAYER\n"
    if has_atmosphere:
        prefix += "#define C3D_ATMOSPHERE\n"
        if all_profiles:
            prefix += "#define C3D_ATMOSPHERE_PROFILES " + ",".join(all_profiles) + "\n"
    if data.get("sky_materials"):
        prefix += "#define C3D_PROCEDURAL_SKY 1\n"
    if any("alpha" in surface for obj in scene["objects"] + scene.get("regions", [])
           for surface in obj["surfaces"]):
        prefix += "#define C3D_ALPHA_TEXTURES 1\n"
    if any("decal" in n for root in data["scenes"].values() for n in rig.walk(root)):
        # Regions are assigned to free slots every frame, so their layers must
        # follow the selected region rather than the previous occupant.
        prefix += "#define C3D_DECALS 16\n"
        for name, items in [("decalLayers", scene["objects"]), ("regionLayers", scene.get("regions", []))]:
            if items:
                prefix += f"constexpr unsigned {name}[]={{" + ",".join(
                    str(item.get("layers", 1)) + "u" for item in items) + "};\n"
    if os.getenv("C3D_PROFILE") == "1":
        prefix += "#define C3D_PROFILE_GEOMETRY 1\n"
    if scale in (4, 8) and any(n.get("particles", {}).get("motion")
                               for root in data["scenes"].values() for n in rig.walk(root)):
        data["trail_scale"] = scale
        prefix += "#define C3D_TRAIL_LAYER 1\n"
    if "copy_slots" in data:
        suffix = "ull" if data.get("wide_meshes") else "u"
        prefix += f"#define C3D_MESH_COPIES {data['copy_count']}\n"
        prefix += f"#define C3D_COPY_MASK {sum(1 << i for i in data['copy_slots'])}{suffix}\n"
        if data.get("moving_copies"):
            prefix += "#define C3D_MOVING_COPIES 1\n"
    slots = rig.slots(data)
    overlays = [n for root in data["scenes"].values() for n in rig.walk(root)
                if "particles" in n or "label3" in n or "billboard3" in n]
    if any(n.get("overlay_depth") for n in overlays):
        prefix += "#define C3D_OVERLAY_DEPTH 1\n"
    if any("billboard3" in n for n in overlays) and scale in (4, 8):
        prefix += "#define C3D_BILLBOARD_LAYER 1\n"
    if os.getenv("C3D_APP_WHEEL_FIT") == "1":
        prefix += "#define C3D_WHEEL_FIT 1\n"
    if overlays:
        prefix += "#define C3D_PROJECT_OVERLAY 1\n"
    if slots:
        prefix += f"#define C3D_GAME_RIG {len(slots)}\n"
        prefix += "constexpr int rigSlots[]={" + ",".join(map(str, slots)) + "};\n"
    if sectors:
        prefix += terrain.defines(sectors)
    if large_grids or sectors:
        prefix += f"#define C3D_GRID_FIRST {len(scene['objects'])}\n"
        if "C3D_APP_RASTER_TRIANGLES" in os.environ:
            prefix += f"#define C3D_GRID_SOURCE_TRIANGLES {triangle_budget}\n"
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
    concave = [shape for root in data["scenes"].values() for n in rig.walk(root)
               for shape in n.get("body3", {}).get("shapes", []) if shape["kind"] == 6]
    indexed = sum(len(s.get("vertices", [])) for s in concave) > 16384
    if not indexed:
        split_static_meshes(data["scenes"])
    data["shape_streams"] = lod.pack_shapes(data["scenes"], min_points=1, separate_meshes=indexed)
    if indexed:
        data["mesh_streams"] = {s["stream"] for s in concave}
    model_store = data.get("sd_store")
    if model_store is not None and indexed:
        # Keep space for the larger collision stream in the two SD files.
        model_store = None
    if model_store is not None:
        prefix += '#include "sd_asset.h"\n'
    payload = packed("model", model, dense, model_store)
    if cube_bytes:
        payload += packed("environmentMaps", cube_bytes, dense, model_store, embed_overflow=True)
    (work / "model.inc").write_text(
        prefix + cube_prefix + illumination + f"constexpr int rasterScale={scale};\n" + payload
    )


def indexed_mesh(stream):
    """Exact Q16 points followed by two little-endian 16-bit indices per word."""
    if not stream or len(stream) % 9:
        raise ValueError("APP1: triângulo incompleto")
    points = list(zip(*[iter(stream)] * 3))
    unique = {point: i for i, point in enumerate(dict.fromkeys(points))}
    if len(unique) > 65536:
        raise ValueError("APP1: mais de 65536 vértices distintos em um colisor")
    header = struct.pack("<II", len(unique), len(points) // 3)
    coords = struct.pack(f"<{3*len(unique)}i", *(x for p in unique for x in p))
    indices = struct.pack(f"<{len(points)}H", *(unique[p] for p in points))
    return header + coords + indices + bytes(-len(indices) % 4)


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


def atlas_pages(raw):
    """Index shared 64-byte runs in a packed 4-bit texture without losing texels."""
    pages, index = {}, bytearray()
    if len(raw) > 65536 * 64:
        return raw, 0
    for pos in range(0, len(raw), 64):
        page = raw[pos:pos+64].ljust(64, b"\0")
        index.extend(struct.pack("<H", pages.setdefault(page, len(pages))))
    size = len(index) + len(pages)*64
    if size * 4 > len(raw) * 3:
        return raw, 0
    return bytes(index) + b"".join(pages), len(index)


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
    page_offset = 0
    if len(raw) > 256 * 1024:
        raw, page_offset = atlas_pages(raw)
    return (
        (f"#define APP_ATLAS_PAGES {page_offset}\n" if page_offset else "")
        + "const uint16_t palette[]={"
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


def decal_data(nodes):
    """Bake filtered RGBA textures and both vertical fade curves once per resource."""
    textures, records, indices = [], [], [0]
    for node in nodes:
        spec = node.get("decal")
        if not spec:
            indices.append(0)
            continue
        pixels = spec["pixels"]
        if len(pixels) != 256 or min(spec["size"]) <= 0:
            raise ValueError("APP1: textura ou volume de Decal inválido")
        if pixels not in textures:
            textures.append(pixels)
        fade = [round(255 * (1 - k / 32) ** spec[key])
                for key in ("lower", "upper") for k in range(33)]
        extent = ",".join(f"{2 / x}f" for x in spec["size"])
        records.append("{{" + extent + "}," + str(spec["mask"]) + "u,decalPixels[" +
                       str(textures.index(pixels)) + "],{" + ",".join(map(str, fade)) + "}}")
        indices.append(len(records))
    if not records or len(records) > 255:
        raise ValueError("APP1: use entre 1 e 255 protótipos de Decal")
    return [
        "constexpr uint8_t decalIndex[]={" + ",".join(map(str, indices)) + "};",
        "constexpr uint32_t decalPixels[][256]={" + ",".join(
            "{" + ",".join(f"{v}u" for v in tex) + "}" for tex in textures) + "};",
        "constexpr struct DecalSpec {float inv[3]; unsigned mask; const uint32_t *pixels; "
        "uint8_t fade[66];} decalSpecs[]={" + ",".join(records) + "};",
    ]


def assets(project, atlas):
    from . import joints
    data = project.data
    dense = data.get("app_deflate", False)
    store = data.get("sd_store")
    lines = [
        atlas_block(atlas, data["key"], data["images"] if data.get("atlas_alpha") else None, data["scale"], dense, store),
        "const char engineLicense[]=" + quote(data.get("engine_license", "")) + ";",
    ]
    jolt = data.get("physics2d", {}).get("jolt")
    lines.extend(joints.compile_joints(project.defs, jolt))
    lines.append(f"constexpr bool rayFaceIndex={int(jolt is None or jolt.get('faces', False))};")
    def number(v):
        if not math.isfinite(v):
            raise ValueError("Número 3D inválido")
        return f"{float(v)}f"

    def vector(v):
        return "{" + ",".join(number(x) for x in v) + "}"

    arms = [(i, n) for i, n in enumerate(project.defs, 1) if n["type"] == "SpringArm3D"]
    if arms:
        lines.append("#define APP_SPRING_ARMS 1")
        lines.append(f"constexpr int armFlags={1 + 16 + (32 if jolt is not None else 0)};")
        specs = []
        for i, n in arms:
            shape = n.get("arm_cast", {})
            if n.get("shape") and not shape:
                raise ValueError("APP1: SpringArm3D sem forma convexa válida")
            vertices = shape.get("vertices", [])
            if vertices:
                lines.append(f"constexpr Triple armHull{i}[]={{" + ",".join(map(vector, vertices)) + "};")
            specs.append("{" + ",".join((str(i), str(shape.get("kind", 0)),
                         vector(shape.get("half", [1, 1, 1])), str(len(vertices)),
                         f"armHull{i}" if vertices else "nullptr")) + "}")
        lines.append("constexpr struct ArmSpec {int def,kind; Triple half; int count; const Triple *points;} "
                     "armSpecs[]={" + ",".join(specs) + "};")
    if project.live_fov:
        lines.append("constexpr float cameraLens[]={0," + ",".join(
            f"{float(n.get('fov', 0)) * (-1 if n.get('keep_width') else 1)}f"
            for n in project.defs) + "};")
    if "copy_slots" in data:
        suffix = "ull" if data.get("wide_meshes") else "u"
        lines.append(f"#define APP_COPY_MASK {sum(1 << i for i in data['copy_slots'])}{suffix}")
    lines.extend(rig.compile_graph(project, lambda name, raw, codec: packed(name, raw, codec, store), dense))
    if project.decals:
        lines.extend(decal_data(project.defs))
    if project.sky:
        skies = sorted(data["sky_materials"].values(), key=lambda s: s["id"])
        environments = [(i, n) for i, n in enumerate(project.defs, 1) if "sky_material" in n]
        if not environments:
            raise ValueError("APP1: use um WorldEnvironment com fundo Sky e ProceduralSkyMaterial")
        _, env = environments[0]
        def profile(n):
            return (skies[n["sky_material"]-1]["colors"], n["sky_energy"], n["fog_density"], n["fog_color"])
        if any(profile(n) != profile(env) for _, n in environments[1:]):
            raise ValueError("APP1: céus e neblina diferentes entre cenas")
        owners = "||".join(f"id=={i}" for i, _ in environments)
        if any(s["id"] != i or len(s["colors"]) != 130 for i, s in enumerate(skies, 1)):
            raise ValueError("APP1: tabela de céu inválida")
        lines += [
            "constexpr uint32_t skyColors[][130]={" + ",".join(
                "{" + ",".join(map(str, s["colors"])) + "}" for s in skies) + "};",
            f"constexpr bool skyOwner(int id){{return {owners};}}",
            f"constexpr float skyEnergy={float(env['sky_energy'])}f, fogDensity={float(env['fog_density'])}f;",
            f"V skyMaterial{{SKY_MATERIAL,{env['sky_material']}}}, fogColor=rgba8({env['fog_color']}u);",
        ]
    high = [0] + [n.get("terrain_high", 0) for n in project.defs]
    if max(high).bit_length() > 32:
        lines.append(f"#define APP_TERRAIN_WORDS {(max(high).bit_length()+31)//32}")
        lines.append("constexpr unsigned short terrainIds[]={" + ",".join(str(v.bit_length()) for v in high) + "};")
    elif any(high):
        lines.append("#define APP_WIDE_TERRAIN 1")
        lines.append("constexpr unsigned terrainHigh[]={" + ",".join(f"{v}u" for v in high) + "};")
    if project.particles:
        from .particles import emitter_data
        lines.extend(emitter_data(project.defs))
        lines.append(f"#define TRAIL_SCALE {data.get('trail_scale', 1)}")
    animated = set(rig.slots(data))
    raw = bytearray()
    offsets = []
    meshes = data.get("mesh_streams", set())
    if meshes:
        lines.append("#define WITH_INDEXED_MESH 1")
    for slot, stream in enumerate(data["shape_streams"]):
        offsets.append(len(raw) // 4)
        raw.extend(indexed_mesh(stream) if slot in meshes else struct.pack(f"<{len(stream)}i", *stream))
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

    if project.vehicles:
        if os.getenv("C3D_APP_WHEEL_FIT") == "1":
            lines.append("#define C3D_WHEEL_FIT 1")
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
    mask_suffix = "ull" if data.get("wide_meshes") else "u"
    if project.mesh_scale:
        pivots = [[0, 0, 0] for _ in range(64 if data.get("wide_meshes") else 32)]
        for n in project.defs:
            if "mesh_pivot" in n and "mesh_slot" in n:
                pivots[n["mesh_slot"]] = n["mesh_pivot"]
        lines.append("constexpr Triple meshPivot[]={" + ",".join(map(vector, pivots)) + "};")
    if project.lamps:
        lamps = project.data["lamp_defaults"]
        if project.live_sun:
            lines.append("constexpr unsigned lampColor[]={" + ",".join(
                str(int.from_bytes(lamp["color"].to_bytes(3, "big"), "little") | 0xff000000) + "u"
                for lamp in lamps) + "};")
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
        if n.get("vehicle") or n.get("vehicle3"):
            raise ValueError("APP1: nó físico ainda não suportado em " + n["path"])
        if b:
            static_grid = n["type"] == "GridMap" and b["kind"] == 0
            if len(bodies) >= 256:
                raise ValueError("APP1: máximo de 256 corpos")
            limit = 16384 if b["kind"] == 0 else 32
            if len(b["shapes"]) > limit:
                raise ValueError(f"{n['path']}: máximo de {limit} formas por corpo")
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
                # Low two bits describe sidedness and height-map winding. A split
                # mesh keeps its original triangle indices in the upper bits.
                mode = int(s.get("backface_collision", False))
                if s.get("heightmap"):
                    mode = 3 if jolt and s.get("heightmap_mesh") else 2
                mode |= s.get("first_face", 0) << 2
                collider_bytes.extend(struct.pack(
                    "<iHH3i9f", child, s["kind"], mode, s.get("index", index), off,
                    count, *s["p"], *s["r"], *s["half"]
                ))
                shapes.append(
                    "{"
                    + ",".join(
                        [
                            str(child),
                            str(s["kind"]),
                            str(mode),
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
                            str(mask << shift) + mask_suffix,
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
            + 32 * int(jolt is not None and n["type"] == "ShapeCast3D")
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
                        + mask_suffix,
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
                print("APP1 excedeu o limite nativo. Recompilando com geometria compacta.")
                compact = True
            elif indexed and "C3D_HULL_INDEX" not in os.environ:
                print("APP1 excedeu o limite nativo. Recompilando sem o índice convexo.")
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
        app_arena=True,
        vehicles="#define WITH_VEHICLES 1" in defines,
        indexed_mesh="#define WITH_INDEXED_MESH 1" in defines,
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
                *(["-DC3D_APP_ARENA"] if src.name == "raster.cpp" else []),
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
