"""Portable project options. Tool paths and device addresses stay on the host."""

import json
from pathlib import Path

FILENAME = "c3d.export.json"
LIMITS = {
    "triangle_budget": range(5000, 16001, 2),
    "raster_triangles": range(1024, 16001, 2),
    "instances": range(1, 33),
    "nodes": range(1, 769),
    "bullet_kib": range(512, 1537),
    "scale": (2, 4, 6, 8),
}
# Resolucao adaptativa da S31 (perfil 3D): false desliga; um objeto ajusta os limites.
ADAPTIVE_SCALES = (4, 6, 8)
ADAPTIVE_RANGES = {"budget_ms": (0.001, 1000.0), "recover_ms": (0.001, 999.0)}
CHOICES = {
    "runtime": ("default", "physics2d", "app1"),
    "android_renderer": ("", "mobile", "gl_compatibility"),
}
TUNING = {
    "triangle_budget": "C3D_APP_TRIANGLES",
    "raster_triangles": "C3D_APP_RASTER_TRIANGLES",
    "nodes": "C3D_APP_NODES",
    "instances": "C3D_APP_INSTANCES",
    "recycle": "C3D_APP_RECYCLE",
    "bullet_kib": "C3D_APP_BULLET_KIB",
    "scale": "C3D_APP_SCALE",
    "wheel_visual_contact": "C3D_APP_WHEEL_FIT",
    "fast_paint": "C3D_APP_FAST_PAINT",
    "profile": "C3D_PROFILE",
    "compact_runtime": "C3D_APP_COMPACT",
    "sd_assets": "C3D_APP_SD_ASSETS",
}


def load(project, override=None):
    path = Path(project) / FILENAME
    if override is None:
        if not path.exists():
            return {}
        override = path.read_text(encoding="utf-8")
    try:
        data = json.loads(override)
    except ValueError as exc:
        raise ValueError(f"{FILENAME}: JSON inválido ({exc})") from exc
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError(f"{FILENAME}: esperado objeto com version=1")
    unknown = data.keys() - {"version", "touch", "adaptive", *TUNING, *CHOICES}
    if unknown:
        raise ValueError(f"{FILENAME}: opções desconhecidas: {', '.join(sorted(unknown))}")
    for key, choices in CHOICES.items():
        if key in data and data[key] not in choices:
            raise ValueError(f"{FILENAME}: {key} inválido")
    for key, values in LIMITS.items():
        if key in data and (type(data[key]) is not int or data[key] not in values):
            raise ValueError(f"{FILENAME}: {key} fora dos limites ({data[key]!r})")
    if "adaptive" in data and data["adaptive"] is not False:
        tuning = data["adaptive"]
        keys = {"max_scale", *ADAPTIVE_RANGES}
        if not isinstance(tuning, dict) or tuning.keys() - keys:
            raise ValueError(f"{FILENAME}: adaptive deve ser false ou um objeto com {', '.join(sorted(keys))}")
        if "max_scale" in tuning and (type(tuning["max_scale"]) is not int or tuning["max_scale"] not in ADAPTIVE_SCALES):
            raise ValueError(f"{FILENAME}: adaptive.max_scale deve ser 4, 6 ou 8")
        for key, (low, high) in ADAPTIVE_RANGES.items():
            if key in tuning and (isinstance(tuning[key], bool) or not isinstance(tuning[key], (int, float))
                                  or not low <= tuning[key] <= high):
                raise ValueError(f"{FILENAME}: adaptive.{key} fora dos limites ({tuning[key]!r})")
        if "recover_ms" in tuning and "budget_ms" in tuning and tuning["recover_ms"] >= tuning["budget_ms"]:
            raise ValueError(f"{FILENAME}: adaptive.recover_ms precisa ser menor que budget_ms")
    for key in TUNING.keys() - LIMITS.keys():
        if key in data and not isinstance(data[key], bool):
            raise ValueError(f"{FILENAME}: {key} deve ser booleano")
    touch = data.get("touch", "")
    if not isinstance(touch, str) or "\0" in touch or (touch and touch.count(":") != 1):
        raise ValueError(f"{FILENAME}: touch requer ações no formato ESQUERDA:DIREITA")
    return data


def configure(env, data):
    """Apply defaults only to the CelerOS build, preserving explicit CI overrides."""
    # Profiles written before APP1 may say "default" or "physics2d".
    # A stale environment must never turn a project into a script package.
    env["C3D_NATIVE_APP"] = "1"
    env.pop("C3D_PHYSICS_2D", None)
    if data.get("touch"):
        env.setdefault("C3D_TOUCH", data["touch"])
    for key, variable in TUNING.items():
        if key in data:
            env.setdefault(variable, str(int(data[key])))
    if "adaptive" in data:
        # A CLI remove o arquivo da copia temporaria: o perfil chega ao addon pelo ambiente.
        env.setdefault("C3D_ADAPTIVE", json.dumps(data["adaptive"]))
