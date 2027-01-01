"""Standalone APP1 for C3D scene programs. No script runtime or physics DLL."""

import json
import math
import os
from pathlib import Path
import subprocess
import wave

import numpy as np

from platforms.godot.dynamics import build_native

HERE = Path(__file__).resolve().parent


def required(scene):
    """Canvas projects link the renderer into their generated node tree."""
    return "canvas" not in scene


def commands(scene, meshes):
    """Constant core_set stream. Round half up, including negative coordinates."""
    result = []

    def emit(key, value, slot=0):
        n = math.floor(value + 0.5)
        if not -2147483648 <= n <= 4294967295:
            raise ValueError("Comando de cena fora de 32 bits")
        result.extend((key | slot << 8, n if n < 2147483648 else n - 4294967296))

    env = scene.get("environment") or {}
    emit(3, -1)
    emit(4, env.get("background", 0x3477B4))
    emit(5, env.get("background", 0xFFDFBD))
    emit(7, env.get("ambient", 0x99AACE))
    for i, solid in enumerate(scene["solids"]):
        for k, value in enumerate(solid):
            emit(64 + k, value * 1000, i)
    emit(63, len(scene["solids"]))
    for i, lamp in enumerate(scene["lights"]):
        kind = ("point", "directional", "spot").index(lamp.get("type", "point"))
        if kind:
            direction = lamp["direction"]
            length = math.hypot(*direction)
            if not length:
                raise ValueError("Luz sem direção")
            if kind == 2:
                outer = lamp.get("outer", 30)
                inner = lamp.get("inner", outer * 0.7)
                if not 0 <= inner <= outer <= 90 or outer < 1:
                    raise ValueError("Cone de luz inválido")
                emit(24, math.cos(math.radians(inner)) * 1e6, i)
                emit(25, math.cos(math.radians(outer)) * 1e6, i)
            for axis, v in enumerate(direction):
                emit(21 + axis, v / length * 1e6, i)
        emit(26, kind, i)
        if kind != 1:
            for axis, v in enumerate(lamp["at"]):
                emit(16 + axis, v * 1000, i)
        emit(19, lamp["color"], i)
        power = lamp.get("power", 1) * 1000
        if not 0 <= power <= 2147483647:
            raise ValueError("Potência da luz inválida")
        emit(20, power, i)
    for i, obj in enumerate(scene["objects"]):
        mesh = meshes[obj["mesh"]]
        emit(32, mesh["id"], i)
        if obj["x"] or obj["y"]:
            x, y = (math.floor(obj[k] * 256 + 0.5) & 65535 for k in ("x", "y"))
            emit(33, x | (y << 16), i)
        if obj["z"]:
            emit(34, obj["z"] * 1000, i)
        if obj.get("scale"):
            emit(44, obj["scale"] * 1000, i)
        if "animation" in obj:
            anim = obj["animation"]
            emit(38, mesh["clips"]["auto"]["id"] | (0 if "fades" in mesh else 140 << 8), i)
            if anim["mode"] == "pingpong":
                emit(46, 3, i)
            if not 0 <= anim["speed"] <= 1000:
                raise ValueError("Velocidade de animação inválida")
            emit(40, anim["speed"] * 1000, i)
    cam = scene["camera"]
    a, b = map(math.radians, (cam["yaw"], cam["pitch"]))
    direction = math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)
    for k, v in enumerate(cam["target"]):
        emit(8 + k, (v + direction[k] * cam["distance"]) * 1000)
        emit(11 + k, v * 1000)
    emit(14, cam["focal"] * 1000)
    return result


def prepare(app, scene, catalog, compress):
    raw = (app / "models.bin").read_bytes()
    packed = compress(raw)
    if len(packed) >= len(raw):
        packed = raw
    lines = [
        f"constexpr unsigned modelBytes={len(raw)};",
        "static const uint8_t model[]={" + ",".join(map(str, packed)) + "};",
    ]
    opts = catalog["adaptive"] or dict(max_scale=2, budget_ms=0, recover_ms=0)
    lines += [
        f"constexpr int maxScale={opts['max_scale']}, budgetUs={round(opts['budget_ms'] * 1000)}, "
        f"recoverUs={round(opts['recover_ms'] * 1000)};"
    ]
    levels = catalog["levels"]
    # Avoid two full redraws per scale on moving outdoor scenes. Use the
    # measured cost to recover resolution once the frame buffers are hot.
    initial = 6 if catalog.get("retainSix") else 4 if scene["stats"]["triangles"] >= 2200 else 2
    lines.append(f"constexpr int startScale={min(opts['max_scale'], initial)};")
    if levels[0].get("prewarm"):
        lines.append("#define APP_PRIME")
    if catalog.get("profile"):
        lines.append("#define APP_PROFILE")
    clips = {}
    refs = []
    for i, meta in enumerate(levels):
        for name in meta["audio"]:
            if name not in clips:
                with wave.open(str(app / name)) as wav:
                    rate = wav.getframerate()
                    pcm = (
                        np.frombuffer(wav.readframes(wav.getnframes()), "<i2")
                        .reshape(-1, wav.getnchannels())
                        .mean(1)
                    )
                pcm = np.interp(
                    np.arange(round(len(pcm) * 11025 / rate)) * rate / 11025, np.arange(len(pcm)), pcm
                )
                clips[name] = f"sound{len(clips)}"
                lines.append(
                    f"static const int16_t {clips[name]}[]={{" + ",".join(map(str, pcm.astype(int))) + "};"
                )
            refs.append("{" + clips[name] + ",sizeof(" + clips[name] + ")/2}")
    for name in clips:
        (app / name).unlink()
    if refs:
        lines += ["#define APP_SOUNDS", "static const Sound sounds[]={" + ",".join(refs) + "};"]
    bus = any(meta["bus"] for meta in levels)
    if bus:
        lines.append("#define APP_INPUT")
    lines.append("static constexpr Level levels[]={")
    base = 0
    for meta in levels:
        c = meta["camera"]
        values = [*c["target"], c["yaw"], c["pitch"], c["distance"], c["maxDistance"]]
        flags = [int(bool(meta.get(key))) for key in ("control", "tap", "combat", "dialogue")]
        keymap = [0] * 256
        for bit, action in enumerate(("left", "right", "up", "down", "accept")):
            for key in meta["bus"].get(action, []):
                if type(key) is not int or key not in range(256):
                    raise ValueError("Tecla HID inválida")
                keymap[key] |= 1 << bit
        flags.extend([base, int(bool(meta["bus"].get("pad"))), int(bool(meta.get("icons")))])
        lines.append(
            "{"
            + ",".join([*(str(float(v)) + "f" for v in values), *map(str, flags)])
            + ",{"
            + ",".join(map(str, keymap))
            + "}},"
        )
        base += len(meta["audio"])
    lines.append("};")
    (app.parent / "addon_config.inc").write_text("\n".join(lines) + "\n")
    desc = (
        "Arraste para andar e toque para agir. Use dois dedos para sair."
        if levels[0]["control"]
        else "Arraste para girar. Use dois dedos para zoom e toque para sair."
    )
    game = bool(scene.get("game") or levels[0]["control"])
    manifest = dict(
        name=app.name,
        packageName="local.c3d." + app.name.lower(),
        version="0.1.0",
        api=70,
        main="main.clrn",
        type="Game" if game else "App",
        category="Games" if game else "Utility",
        author="C3D",
        description=desc,
        boards=["guition-s31"],
        requires=["native", "psram"],
        permissions=["input"] if bus else [],
        topbar=False,
    )
    (app / "app.json").write_text(json.dumps(manifest, indent=2) + "\n")
    scene["auto"].append(
        f"APP1 nativo, simulação e vídeo a 30 Hz. Modelos embarcados em {len(packed)} bytes."
    )


def compile_app(app, entry=HERE / "addon_app.cpp"):
    sdk = build_native.sdk_module()
    tc = sdk.find_toolchain(True)
    build_native.CACHE.mkdir(parents=True, exist_ok=True)
    flags = [
        *sdk.RV_FLAGS,
        "-march=" + sdk.RV_S31,
        "-mno-cm-popret",
        *sdk.COMMON_FLAGS,
        "-O3",
        "-ffunction-sections",
        "-fdata-sections",
        "-fno-strict-aliasing",
        "-fwrapv",
        "-fno-math-errno",
        "-I",
        app.parent,
        "-I",
        HERE,
        "-I",
        Path(sdk.HERE) / "common",
    ]
    objects = []
    for src in (entry, Path(sdk.HERE) / "runtime.c"):
        obj = app.parent / (src.stem + ".o")
        cxx = src.suffix == ".cpp"
        subprocess.run(
            [
                tc["g++" if cxx else "gcc"],
                *flags,
                *(sdk.CXX_FLAGS if cxx else ["-std=c11"]),
                "-c",
                src,
                "-o",
                obj,
            ],
            check=True,
            timeout=120,
        )
        objects.append(obj)
    build_native.link_module("addons", app / "main.clrn", sdk, tc, objects, app=True)
    (app / "models.bin").unlink()
    build_native.report_package(app)
    if {f.name for f in app.iterdir()} != {"app.json", "main.clrn"}:
        raise ValueError("Pacote APP1 com arquivos inesperados")


def replay(trace):
    for e in trace:
        if isinstance(e, list):
            x, y = e
            e = {}
        else:
            x, y = -1, -1
            e = e or {}
        yield (
            " ".join(
                map(str, [x, y, *(int(e.get(k, 0)) for k in ("key", "down", "buttons", "dpad", "lx", "ly"))])
            )
            + "\n"
        )


def preview(app, sdk, image, ms):
    work = app.parent
    exe = work / "host"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O2",
            "-I",
            work,
            "-I",
            sdk / "tools/native/common",
            HERE / "addon_host.cpp",
            "-o",
            exe,
        ],
        check=True,
    )
    path = os.getenv("C3D_TOUCH_TRACE")
    trace = json.loads(Path(path).read_text()) if path else [None] * ((ms * 30 + 999) // 1000)
    if not isinstance(trace, list) or len(trace) > 10000:
        raise ValueError("Trilha de entrada inválida")
    raw = subprocess.check_output([exe], input="".join(replay(trace)).encode(), timeout=90)
    if len(raw) != 1024 * 600 * 2:
        raise ValueError("Framebuffer APP1 incompleto")
    if image:
        from PIL import Image

        pixels = np.frombuffer(raw, ">u2").reshape(600, 1024)
        channels = [((pixels >> shift) & mask) * 255 // mask for shift, mask in ((11, 31), (5, 63), (0, 31))]
        Image.fromarray(np.stack(channels, axis=2).astype(np.uint8)).save(image)
        print("APP1:", image)
    return raw
