"""Run the Godot reference, CLRN export, lint, native preview and JS assertions."""

from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.dynamics import build_native  # noqa: E402


def check_hull_scan():
    import random
    from platforms.godot.aot.hull_index import support_table

    with tempfile.TemporaryDirectory() as path:
        binary = Path(path) / "hull_support"
        rng = random.Random(317)
        fixtures = []
        for n, magnitude in ((48, 16), (112, 65536), (129, 2**30), (777, 2**31 - 1)):
            stream = [rng.randint(-magnitude, magnitude) for _ in range(3 * n)]
            # Duplicates and coplanar extrema exercise the first-maximum rule.
            stream[:12] = [magnitude, 0, 0, magnitude, 0, 0, magnitude, 1, 0, magnitude, -1, 0]
            table = support_table(stream)
            assert table is not None
            fixtures.append(
                "{static const int32_t points[]={" + ",".join(map(str, stream)) +
                "}; static const uint16_t index[]={" + ",".join(map(str, table)) +
                "}; verifyIndex(points, index);}"
            )
        (Path(path) / "hulls.inc").write_text("\n".join(fixtures))
        subprocess.run(
            [
                "g++", "-std=c++17", "-Os", "-fsanitize=address,undefined",
                "-fno-sanitize-recover=all", "-no-pie",
                "-I", build_native.dependency("bullet") / "src", "-I", path, "-DC3D_HULL_INDEX",
                ROOT / "tests/hull_support.cpp", "-o", binary,
            ],
            check=True,
        )
        subprocess.run([binary], check=True, timeout=30)


def check_hull_triangle():
    _, _, objects = build_native.compile_sources(["bullet"], host=True, library_only=True)
    with tempfile.TemporaryDirectory() as path:
        binary = Path(path) / "hull_triangle"
        subprocess.run(
            [
                "g++", "-std=c++17", "-Os", "-fno-rtti", "-fsanitize=address,undefined",
                "-fno-sanitize-recover=all", "-no-pie",
                "-I", build_native.dependency("bullet") / "src",
                ROOT / "tests/hull_triangle.cpp", *objects, "-o", binary,
            ],
            check=True,
        )
        subprocess.run([binary], check=True, timeout=30)


def check(name, engines, variant=None):
    with tempfile.TemporaryDirectory() as path:
        temp = Path(path)
        scene = temp / "project"
        shutil.copytree(ROOT / "tests/fixtures" / name, scene, ignore=shutil.ignore_patterns(".godot"))
        if variant:
            world = scene / "world.tscn"
            original = world.read_text()
            source = original
            if variant == "polygon2":
                source = source.replace(
                    'type="CollisionShape2D" parent="Floor"]\nshape = SubResource("floor")',
                    'type="CollisionPolygon2D" parent="Floor"]\npolygon = PackedVector2Array(-280,-15, 280,-15, 280,15, -280,15)',
                )
            if variant == "convex2":
                source = source.replace(
                    'type="RectangleShape2D" id="floor"]\nsize = Vector2(560, 30)',
                    'type="ConvexPolygonShape2D" id="floor"]\npoints = PackedVector2Array('
                    "-280,-5, -275,-12, -260,-15, 260,-15, 275,-12, 280,-5, "
                    "280,5, 275,12, 260,15, -260,15, -275,12, -280,5)",
                )
            if variant == "polygon3":
                source = source.replace(
                    'type="CollisionShape3D" parent="Floor"]\nshape = SubResource("box")',
                    'type="CollisionPolygon3D" parent="Floor"]\npolygon = PackedVector2Array(-5,-0.5, 5,-0.5, 5,0.5, -5,0.5)\ndepth = 8.0',
                )
            if variant in ("fields2", "fields3"):
                dim = variant[-1] + "D"
                size = "Vector2(900, 900)" if dim == "2D" else "Vector3(20, 20, 20)"
                shape = "RectangleShape2D" if dim == "2D" else "BoxShape3D"
                resource = f'[sub_resource type="{shape}" id="zone"]\nsize = {size}\n'
                source = source.replace("[node ", resource + "[node ", 1)
                mask = 2147483648 if dim == "2D" else 2
                if dim == "3D":
                    source = source.replace(
                        "position = Vector3(1, 3, 0)", "position = Vector3(1, 3, 0)\ncollision_layer = 3"
                    )
                for i, mode in enumerate((1, 2, 3)):
                    source = source.replace(
                        "[connection ",
                        f"""[node name="Field{i}" type="Area{dim}" parent="."]
collision_layer = 0
collision_mask = {mask}
monitoring = false
priority = {3 - i}.0
gravity_space_override = {mode}
gravity = {((2, 4, 20)[i]) * (100 if dim == "2D" else 1)}.0
linear_damp_space_override = 3
linear_damp = 0.1
[node name="Shape" type="CollisionShape{dim}" parent="Field{i}"]
shape = SubResource("zone")
[connection """,
                        1,
                    )
            if variant == "height":
                terrain = (
                    '[sub_resource type="HeightMapShape3D" id="terrain"]\nmap_width = 5\nmap_depth = 5\n'
                    "map_data = PackedFloat32Array(" + ", ".join(["0.5"] * 25) + ")\n"
                )
                source = source.replace('[node name="SpaceLab"', terrain + '[node name="SpaceLab"').replace(
                    'shape = SubResource("box")', 'shape = SubResource("terrain")', 1
                )
            assert source != original
            world.write_text(source)
        # With faster rendering, the first physics_frame may still see
        # the scene at rest. Step exactly once per reference frame.
        rate = re.search(r"^common/physics_ticks_per_second\s*=\s*(\d+)",
                         (scene / "project.godot").read_text(), re.MULTILINE)
        out = subprocess.run(
            [
                os.getenv("GODOT", "godot"),
                "--headless",
                "--fixed-fps",
                rate[1] if rate else "60",
                "--path",
                scene,
                "--script",
                ROOT / "tests/physics_reference.gd",
            ],
            timeout=30,
            check=True,
            text=True,
            capture_output=True,
        )
        if "ERROR:" in out.stderr:
            raise ValueError(out.stderr)
        (line,) = (s for s in out.stdout.splitlines() if s.startswith("C3D_REFERENCE "))
        reference = json.loads(line.split(" ", 1)[1])
        reference["engines"] = engines
        oracle = temp / "reference.json"
        oracle.write_text(json.dumps(reference))
        archive = temp / "app.zip"
        subprocess.run(
            [sys.executable, ROOT / "platforms/godot/export.py", scene, "--zip", archive],
            env=dict(os.environ, C3D_VERIFY_POSES="1") if len(engines)==2 else None,
            timeout=240,
            check=True,
        )
        with zipfile.ZipFile(archive) as package:
            package.extractall(temp)
        (app,) = temp.glob("G*/app.json")
        flags = (app.parent / "world.bin").read_bytes()[112:128]
        if len(engines) == 2:
            assert flags == b"CIO1" + bytes(8) + b"JOB1"
        else:
            assert flags == bytes(16)
        addon = temp / "world.node"
        build_native.build(engines, addon, host=True)
        if len(engines) == 2:
            subprocess.run(["node", ROOT / "tests/dynamics_native.js", addon], timeout=30, check=True)
        subprocess.run(
            ["node", ROOT / "tests/godot_dynamics.js", app.parent, addon, oracle], timeout=30, check=True
        )


if __name__ == "__main__":
    check_hull_scan()
    check_hull_triangle()
    if sys.argv[1:] == ["--hulls"]:
        sys.exit(0)
    check("rigid2d", ["box2d"])
    check("rigid3d", ["bullet"])
    check("mixed_physics", ["box2d", "bullet"])
    check("rigid2d", ["box2d"], "polygon2")
    check("rigid3d", ["bullet"], "polygon3")
    check("rigid3d", ["bullet"], "height")
    check("rigid2d", ["box2d"], "fields2")
    check("rigid3d", ["bullet"], "fields3")
    check("rigid2d", ["box2d"], "convex2")
