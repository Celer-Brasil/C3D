"""Compile fixed Godot lights and local bounds of moving shadow casters."""

import math
import os


def _record(values):
    return "{" + ",".join(map(str, values)) + "}"


def _f(x):
    if not math.isfinite(x) or abs(x) > 3e38:
        raise ValueError("APP1: parâmetro de iluminação inválido")
    return f"{x:.8e}f"


def _vector(values):
    return _record(map(_f, values))


def _caster(slot, obj):
    points = [p for s in obj["surfaces"] for p in s["points"]]
    if not points:
        return None
    axes = [(min(a), max(a)) for a in zip(*points)]
    center = [(a + b) / 2 for a, b in axes]
    # An inscribed sphere for near-round meshes. Avoid turning thin
    # indicators, ribbons or flat decorations into opaque volumes.
    radii = sorted((b - a) / 2 for a, b in axes)
    if radii[0] < 0.001 or radii[0] < radii[1] * 0.25 or radii[2] > radii[0] * 12:
        return None
    return _record([slot, _vector(center), _f(radii[0])])


def active(scene):
    return os.environ.get("C3D_APP_LIGHTS", "1") != "0" and any(
        "range" in lamp or "shadow" in lamp for lamp in scene.get("lights", [])
    )


def tone_curve(mode, white):
    """Map square-root linear RGB to SDR, with a finer grid near black.

    Filmic and extended Reinhard follow the SDR response in Godot's
    renderer_rd/shaders/effects/tonemap.glsl. Normalize before sRGB.
    """
    if not math.isfinite(white) or white <= 0:
        raise ValueError("APP1: ponto branco inválido")

    def filmic(x):
        # Hable curve, bias 2, with the black offset folded into the numerator.
        return x * (0.88 * (29 / 30) * x + 0.04) / (x * (0.88 * x + 0.6) + 0.06)

    def encode(t):
        x = (t / 255) ** 2
        if mode == "filmic":
            y = filmic(x) / filmic(white)
        elif mode == "reinhard":
            y = x * (1 + x / white**2) / (1 + x)
        else:
            raise ValueError("APP1: curva tonal inválida")
        v = 12.92 * y if y <= .0031308 else 1.055 * y ** (1 / 2.4) - .055
        return min(247, round(255 * v))

    return [encode(i) for i in range(1024)]


def compile_lights(scene):
    """Emit per-scene constants instead of populating the six legacy slots."""
    enabled = os.environ.get("C3D_APP_LIGHTS", "1")
    if enabled not in ("0", "1"):
        raise ValueError("C3D_APP_LIGHTS deve ser 0 ou 1")
    if enabled == "0":
        return ""
    lights = scene["lights"]
    exposure = scene.get("environment", {}).get("exposure", 1.0)
    if not math.isfinite(exposure) or exposure < 0:
        raise ValueError("APP1: exposição inválida")
    # The renderer uses a square-root transfer function after linear lighting.
    gain = f"#define C3D_EXPOSURE {_f(math.sqrt(exposure))}\n" if exposure != 1 else ""
    env = scene.get("environment", {})
    if "tonemap" in env:
        lut = tone_curve(env["tonemap"], env.get("white", 1))
        gain += "#define C3D_TONE_CURVE " + _record(lut) + "\n"
        if "ambient_bg" in env:
            env.setdefault("ambient", env["ambient_bg"])
    if not active(scene):
        return gain
    if len(lights) > 32:
        raise ValueError("APP1: no máximo 32 luzes fixas por nível")
    curves = {}
    records = []

    def curve(key, sample):
        if key not in curves:
            curves[key] = len(curves), _vector(sample(k / 32) for k in range(33))
        return curves[key][0]

    moving = scene.get("moving_omni", False)
    if scene.get("live_sun"):
        gain += "#define C3D_LIVE_SUN 1\n"
    if moving:
        gain += "#define C3D_LIVE_OMNI\n"
    for lamp in lights:
        distance = lamp.get("range", 0)
        inv_range = 0.0
        radial = angular = -1
        cone = 0.0
        if lamp["type"] != "directional":
            if not math.isfinite(distance) or distance <= 0:
                raise ValueError("APP1: alcance da luz deve ser positivo")
            inv_range = 1 / distance
            decay = lamp["attenuation"]
            # The range cutoff is squared and smooth. Tabulate the authored
            # exponent once per distinct profile, avoiding powf on the S31.
            if moving and lamp["type"] != "spot":
                # Distance attenuation stays in metres as the cutoff animates.
                radial = curve(("metres", distance, decay),
                               lambda t: 1 / max(0.1, t * distance) ** decay)
            else:
                radial = curve(
                    ("range", distance, decay),
                    lambda t: (1 - t**4) ** 2 / max(0.1, t * distance) ** decay,
                )
            if lamp["type"] == "spot":
                cone = 1 / (1 - math.cos(math.radians(lamp["outer"])))
                angle = lamp["angle_attenuation"]
                # RenderingDevice uses the reciprocal of the Inspector value.
                # A zero attenuation is the limiting hard-edged cone.
                if angle < 0 or not math.isfinite(angle):
                    raise ValueError("APP1: atenuação angular inválida")
                angular = curve(("cone", angle), lambda t: 1 - t**(1 / max(angle, 1e-6)))
        rgb = [(lamp["color"] >> i & 255) / 255 for i in (16, 8, 0)]
        records.append(
            _record([
                _vector(lamp["at"]), _vector(lamp["direction"]),
                _vector(c * c for c in rgb), _f(lamp["power"]),
                _f(inv_range), _f(cone), radial, angular, int(lamp.get("shadow", False)),
                *([_f(inv_range)] if moving else []),
            ])
        )
    scene["lights"] = []
    casters = []
    if scene.get("script_shadows") or any(lamp.get("shadow") for lamp in lights):
        for slot, obj in enumerate(scene["objects"]):
            if obj.get("rigid") and obj.get("cast_shadow"):
                caster = _caster(slot, obj)
                if caster:
                    casters.append(caster)
    tables = [table for _, table in curves.values()] or ["{}"]
    gloss = [obj.get("gloss", [0, 1]) for obj in scene["objects"]]
    if any(strength > 0 for strength, _ in gloss):
        values = [_vector([.16 * strength**2, max(.08, rough**2)]) for strength, rough in gloss]
        gain += "#define C3D_GLOSS " + _record(values) + "\n"
    coats = [obj.get("coat", [0, 0]) for obj in scene["objects"]]
    coating = ""
    if any(amount > 0 for amount, _ in coats):
        # Approximate the clear layer with a white lobe above the base color.
        # The width is limited by the vertex density of the reduced mesh.
        values = [_vector([amount, 1 / (0.018 + rough * rough)]) for amount, rough in coats]
        coating = "#define C3D_CLEARCOAT " + _record(values) + "\n"
    print(f"APP1: {len(records)} luzes, {len(curves)} curvas, {len(casters)} sombras de contato")
    return (
        gain + "#define C3D_SCENE_LIGHTS " + _record(records) + "\n"
        "#define C3D_LIGHT_CURVES " + _record(tables) + "\n"
        + ("#define C3D_CONTACTS " + _record(casters) + "\n" if casters else "")
        + coating
    )
