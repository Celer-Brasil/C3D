"""Assa um comodo no Blender: cor (Cycles) e profundidade exata por pixel.

blender -b --factory-startup -P bake.py -- cenario.py comodo saida [amostras [camera]]

O cenario define ROOMS = {nome: funcao(Kit)}. O Kit monta a cena e anota
colisao, luzes, cameras e portas, entao o jogo usa os mesmos numeros da imagem.
"""
import bpy, importlib.util, json, math, pathlib, sys, zlib
import numpy as np
from mathutils import Matrix, Vector

W, H = 800, 600


def srgb(c):
    f = lambda v: v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    return tuple(f((c >> s & 255) / 255) for s in (16, 8, 0))


class Kit:
    def __init__(self):
        self.solids, self.lights, self.views, self.meta = [], [], [], {}
        self.materials = {}
        self.ambient = 0x202428

    # -- materiais procedurais
    def material(self, color, kind="liso", rough=.6, metal=0, dark=None, scale=1, glow=0, *, emission=None):
        key = (color, kind, rough, metal, dark, scale, glow)
        if glow and emission is not None and emission != color:
            key += (emission,)
        if key in self.materials:
            return self.materials[key]
        m = bpy.data.materials.new("m%d" % len(self.materials))
        m.use_nodes = True
        t = m.node_tree
        b = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        one = (*srgb(color), 1)
        two = (*(srgb(dark) if dark is not None else tuple(v * .45 for v in one[:3])), 1)
        b.inputs["Base Color"].default_value = one
        if glow:
            b.inputs["Emission Color"].default_value = one if emission is None else (*srgb(emission), 1)
            b.inputs["Emission Strength"].default_value = glow
        new, link = t.nodes.new, t.links.new
        if kind == "agua":
            b.inputs["IOR"].default_value = 1.333
            b.inputs["Transmission Weight"].default_value = .28
            place = new("ShaderNodeTexCoord")
            grit = new("ShaderNodeTexNoise")
            grit.inputs["Scale"].default_value = 3.8 * scale
            grit.inputs["Detail"].default_value = 2.2
            bump = new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = .38
            bump.inputs["Distance"].default_value = .036
            link(place.outputs["Object"], grit.inputs["Vector"])
            link(grit.outputs["Fac"], bump.inputs["Height"])
            link(bump.outputs["Normal"], b.inputs["Normal"])
        elif kind != "liso":
            place = new("ShaderNodeTexCoord")
            grit = new("ShaderNodeTexNoise")
            grit.inputs["Scale"].default_value = 3.2 * scale
            grit.inputs["Detail"].default_value = 9
            grit.inputs["Roughness"].default_value = .68
            link(place.outputs["Object"], grit.inputs["Vector"])
            ramp = new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = .36, .66
            ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = two, one
            link(grit.outputs[0], ramp.inputs["Fac"])
            color_out, height = ramp.outputs["Color"], grit.outputs[0]
            if kind == "tabua":
                # Fibra esticada em X do objeto.
                stretch = new("ShaderNodeMapping")
                stretch.inputs["Scale"].default_value = (.7, 14, 14)
                link(place.outputs["Object"], stretch.inputs["Vector"])
                link(stretch.outputs["Vector"], grit.inputs["Vector"])
            elif kind in ("azulejo", "tijolo"):
                brick = new("ShaderNodeTexBrick")
                brick.inputs["Scale"].default_value = scale
                brick.inputs["Mortar Size"].default_value = .012 if kind == "azulejo" else .018
                if kind == "azulejo":
                    brick.offset = 0
                    brick.inputs["Brick Width"].default_value = brick.inputs["Row Height"].default_value = .3
                brick.inputs["Mortar"].default_value = tuple(v * .35 for v in two[:3]) + (1,)
                link(ramp.outputs["Color"], brick.inputs["Color1"])
                shade = new("ShaderNodeMix")
                shade.data_type = "RGBA"
                shade.inputs[0].default_value = .35
                link(ramp.outputs["Color"], shade.inputs[6])
                shade.inputs[7].default_value = two
                link(shade.outputs[2], brick.inputs["Color2"])
                flat = new("ShaderNodeVectorMath")
                flat.operation = "MULTIPLY"
                link(place.outputs["UV"], flat.inputs[0])
                flat.inputs[1].default_value = (1, 1, 1)
                link(flat.outputs[0], brick.inputs["Vector"])
                color_out, height = brick.outputs["Color"], brick.outputs["Fac"]
            link(color_out, b.inputs["Base Color"])
            bump = new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = .28
            bump.inputs["Distance"].default_value = -.01 if kind in ("azulejo", "tijolo") else .012
            link(height, bump.inputs["Height"])
            link(bump.outputs["Normal"], b.inputs["Normal"])
            if kind == "molhado":
                wet = new("ShaderNodeMapRange")
                wet.inputs["From Min"].default_value, wet.inputs["From Max"].default_value = .42, .6
                wet.inputs["To Min"].default_value, wet.inputs["To Max"].default_value = .06, rough
                link(grit.outputs[0], wet.inputs["Value"])
                link(wet.outputs[0], b.inputs["Roughness"])
        self.materials[key] = m
        return m

    # -- formas
    def _own(self, obj, mat, bevel):
        obj.data.materials.append(mat)
        if bevel:
            mod = obj.modifiers.new("b", "BEVEL")
            mod.width, mod.segments, mod.limit_method = bevel, 2, "ANGLE"
        return obj

    def box(self, lo, hi, mat, solid=False, bevel=.012, yaw=0, tilt=0, roll=0):
        lo, hi = Vector(lo), Vector(hi)
        size, mid = hi - lo, (lo + hi) / 2
        v = [((i & 1) - .5, (i >> 1 & 1) - .5, (i >> 2 & 1) - .5) for i in range(8)]
        f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
        me = bpy.data.meshes.new("caixa")
        me.from_pydata([(a * size.x, b * size.y, c * size.z) for a, b, c in v], [], f)
        uv = me.uv_layers.new()
        for p in me.polygons:
            axis = max(range(3), key=lambda i: abs(p.normal[i]))
            for li in p.loop_indices:
                q = me.vertices[me.loops[li].vertex_index].co + mid
                uv.data[li].uv = ((q.y, q.z), (q.x, q.z), (q.x, q.y))[axis]
        o = bpy.data.objects.new("caixa", me)
        o.location = mid
        o.rotation_euler = (math.radians(roll), math.radians(tilt), math.radians(yaw))
        bpy.context.collection.objects.link(o)
        if solid:
            c, s = abs(math.cos(math.radians(yaw))), abs(math.sin(math.radians(yaw)))
            hx, hy = (size.x * c + size.y * s) / 2, (size.x * s + size.y * c) / 2
            self.solid(mid.x - hx, mid.y - hy, mid.x + hx, mid.y + hy)
        return self._own(o, mat, min(bevel, min(size) * .3))

    def solid(self, x0, y0, x1, y1):
        self.solids.append([round(v, 3) for v in (x0, y0, x1, y1)])

    def rod(self, a, b, r, mat, solid=False, sides=20, r2=None):
        a, b = Vector(a), Vector(b)
        bpy.ops.mesh.primitive_cone_add(vertices=sides, radius1=r, radius2=r if r2 is None else r2, depth=(b - a).length, location=(a + b) / 2)
        o = bpy.context.object
        o.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
        if sides > 8:
            for p in o.data.polygons:
                p.use_smooth = len(p.vertices) == 4
        if solid:
            self.solid(a.x - r, a.y - r, a.x + r, a.y + r)
        return self._own(o, mat, 0)

    def ball(self, at, r, mat, squash=1, *, segments=24, rings=14):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=r, location=at)
        o = bpy.context.object
        o.scale.z = squash
        for p in o.data.polygons:
            p.use_smooth = True
        return self._own(o, mat, 0)

    def ring(self, at, r, thick, mat, turn=(0, 0, 0), *, segments=32, rings=10):
        bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=thick, major_segments=segments, minor_segments=rings, location=at, rotation=[math.radians(v) for v in turn])
        o = bpy.context.object
        for p in o.data.polygons:
            p.use_smooth = True
        return self._own(o, mat, 0)

    def cable(self, points, r, mat):
        cu = bpy.data.curves.new("cabo", "CURVE")
        cu.dimensions, cu.bevel_depth = "3D", r
        s = cu.splines.new("NURBS")
        s.points.add(len(points) - 1)
        for p, q in zip(s.points, points):
            p.co = (*q, 1)
        s.use_endpoint_u = True
        s.order_u = 3
        o = bpy.data.objects.new("cabo", cu)
        bpy.context.collection.objects.link(o)
        o.data.materials.append(mat)
        return o

    # -- luz e camera
    def lamp(self, at, watts, color, size=.08, game=True):
        l = bpy.data.lights.new("luz", "POINT")
        l.energy, l.color, l.shadow_soft_size = watts, srgb(color), size
        o = bpy.data.objects.new("luz", l)
        o.location = at
        bpy.context.collection.objects.link(o)
        if game:
            self.lights.append({"at": list(at), "color": color, "power": round(watts / (4 * math.pi ** 2), 4)})

    def panel(self, at, look, w, h, watts, color):
        """Luz de area so da imagem (janela, fresta)."""
        l = bpy.data.lights.new("area", "AREA")
        l.shape, l.size, l.size_y, l.energy, l.color = "RECTANGLE", w, h, watts, srgb(color)
        o = bpy.data.objects.new("area", l)
        o.location = at
        o.rotation_euler = (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(o)
        return o

    def view(self, name, eye, at, zone, focal=.95):
        """zone = retangulos do piso em que esta camera vale."""
        self.views.append({"name": name, "eye": list(eye), "at": list(at), "focal": focal, "zone": zone if isinstance(zone[0], (list, tuple)) else [zone]})


def shoot(kit, out, samples, only=None, resolution=(W, H)):
    W, H = resolution
    scene = bpy.context.scene
    r = scene.render
    r.engine = "CYCLES"
    r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100
    c = scene.cycles
    c.samples, c.use_denoising, c.max_bounces = samples, True, 6
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == "OPTIX"
        c.device = "GPU"
    except Exception as e:
        print("sem GPU:", e)
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("mundo")
    scene.world = world
    world.use_nodes = True
    back = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    back.inputs[0].default_value = (*srgb(kit.ambient), 1)
    back.inputs[1].default_value = 1
    r.image_settings.file_format = "PNG"
    deps = None
    for i, v in enumerate(kit.views):
        if only is not None and i != only:
            continue
        cam = bpy.data.cameras.new("cam")
        cam.sensor_width, cam.lens, cam.clip_start = 36, 36 * v["focal"], .05
        o = bpy.data.objects.new("cam", cam)
        o.location = v["eye"]
        if "camera_axes" in v:
            o.rotation_mode = "QUATERNION"
            o.rotation_quaternion = Matrix(v["camera_axes"]).transposed().to_quaternion()
        else:
            o.rotation_euler = (Vector(v["at"]) - Vector(v["eye"])).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(o)
        scene.camera = o
        r.filepath = str(out / ("%d.png" % i))
        bpy.ops.render.render(write_still=True)
        deps = bpy.context.evaluated_depsgraph_get()
        m = o.matrix_world
        right, up, fwd = m.col[0].xyz, m.col[1].xyz, -m.col[2].xyz
        v.update(right=list(right), up=list(up), fwd=list(fwd))
        z = np.zeros((H, W), np.float32)
        px = v["focal"] * W
        eye = Vector(v["eye"])
        cast = scene.ray_cast
        for y in range(H):
            base = fwd + up * ((H / 2 - y - .5) / px)
            for x in range(W):
                hit, p, *_ = cast(deps, eye, base + right * ((x + .5 - W / 2) / px), distance=100)
                if hit:
                    z[y, x] = (p - eye).dot(fwd)
        np.save(out / ("%d.npy" % i), z)
        (out / ("%d.json" % i)).write_text(json.dumps(v))


def main():
    source, room, out, *rest = sys.argv[sys.argv.index("--") + 1:]
    spec = importlib.util.spec_from_file_location("cenario", source)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module="cycles")
    kit = Kit()
    mod.ROOMS[room](kit)
    out = pathlib.Path(out) / room
    out.mkdir(parents=True, exist_ok=True)
    shoot(kit, out, int(rest[0]) if rest else 96, int(rest[1]) if len(rest) > 1 else None,
          getattr(mod, "RESOLUTION", (W, H)))
    (out / "room.json").write_text(json.dumps({"solids": kit.solids, "lights": kit.lights, "views": kit.views, "ambient": kit.ambient, **kit.meta}))


if __name__ == "__main__":
    main()
