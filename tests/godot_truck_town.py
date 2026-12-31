"""Compara os veículos de Truck Town no Godot/Jolt e no APP1/Bullet."""

import argparse
import concurrent.futures
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.godot_aot import verify
from tests.godot_character import build_replay
from tests.godot_cubio import checked_blob
from tests.godot_patrol import save_frame

FIXTURE = ROOT / "tests/fixtures/truck_town"
TOUCH = "turn_left,turn_right:accelerate,reverse"
APP = "NTruckDrive"


def download(project, local):
    manifest = json.loads((FIXTURE / "files.json").read_text())

    def fetch(item):
        path, oid = item
        data = checked_blob(local, manifest["revision"], path, oid)
        target = project / path.removeprefix(manifest["prefix"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, manifest["files"].items()))


def drive_fixture(original, project):
    """Keep the authored chassis and driving code. Isolate them from town, sound and VFX."""
    project.mkdir()
    for name in ("project.godot", "icon.webp", "icon.webp.import", "default_bus_layout.tres",
                 "LICENSE.md", "README.md"):
        shutil.copy2(original / name, project)
    shutil.copytree(original / "vehicles", project / "vehicles")
    shutil.copy2(FIXTURE / "road.tscn", project)
    config = project / "project.godot"
    config.write_text(config.read_text().replace(
        "res://car_select/car_select.tscn", "res://road.tscn"
    ).replace('config/name="Truck Town"', 'config/name="Truck Drive"'))
    scene = project / "vehicles/car_base.tscn"
    scene.write_text(scene.read_text().split('[node name="EngineSound"')[0])
    vehicle = project / "vehicles/vehicle.gd"
    s = vehicle.read_text()
    vehicle.write_text(
        s[:s.index("var turbometer")] + "var _steer_target := 0.0\n\n"
        + s[s.index("func _physics_process"):s.index("\t# Engine sound")]
        + s[s.index("\t# Automatically accelerate"):s.index("\tprevious_speed = linear_velocity")]
    )
    camera = project / "vehicles/follow_camera.gd"
    s = camera.read_text()
    camera.write_text(
        "extends Camera3D\n\n" + s[s.index("@export var min_distance"):s.index("var camera_type")]
        + "func _ready() -> void:\n\ttop_level = true\n\nfunc _physics_process(_delta: float) -> void:\n"
        + s[s.index("\t\tvar target"):s.index("\telif camera_type")].replace("\t\t", "\t")
    )
    (project / "c3d.export.json").write_text(json.dumps({
        "version": 1, "runtime": "app1", "touch": TOUCH, "android_renderer": "mobile",
    }, indent=2) + "\n")


def city_fixture(original, project, trees=False):
    """Compose the upstream menu, minivan and glTF town, including its collision shapes."""
    drive_fixture(original, project)
    (project / "road.tscn").unlink()
    profile = dict(version=1, runtime="app1", android_renderer="mobile",
                   touch="turn_left,turn_right:boost,reverse",
                   compact_runtime=True, scale=4, bullet_kib=896, sd_assets=True,
                   fast_paint=True, nodes=176 if trees else 128, triangle_budget=12000,
                   raster_triangles=3400 if trees else 5600)
    (project / "c3d.export.json").write_text(json.dumps(profile, indent=2) + "\n")
    for folder in ("car_select", "town"):
        shutil.copytree(original / folder, project / folder)
    for name in ("trucktown.png", "trucktown.png.import", "speedometer.gd", "speedometer.gd.uid"):
        shutil.copy2(original / name, project)
    config = (original / "project.godot").read_text()
    (project / "project.godot").write_text(config.replace(
        'config/name="Truck Town"', 'config/name="Truck Portal"'))

    menu = project / "car_select/car_select.tscn"
    s = menu.read_text()
    s = s[:s.index('[node name="TrailerTruck"')] + s[s.index('[node name="MoodPanel"'):]
    menu.write_text(s[:s.index('[connection signal="pressed" from="CarContainer/TrailerTruck"')]
                    + s[s.index('[connection signal="toggled"'):])
    script = menu.with_suffix(".gd")
    s = script.read_text()
    script.write_text(
        s[:s.index("func _on_trailer_truck_pressed")]
        + s[s.index("func _on_mute_toggled"):]
    )

    town = project / "town/town_scene.tscn"
    t = town.read_text()
    resources = ("town_model.gltf", "town_scene.gd", "cement.tres", "grass.tres", "speedometer.gd", "sky_day.tres",
                 "town/ui/turbometer")
    if trees:
        resources += ("town/tree/scene.gltf",)
    header = "\n".join(
        line for line in t[:t.index("[sub_resource")].splitlines()
        if not line.startswith("[ext_resource") or any(key in line for key in resources)
    )
    back = t.index('[node name="Back"')
    speed = t.index('[node name="Speedometer"')
    header += "\n" + t[t.index('[sub_resource type="Sky"'):t.index('[sub_resource type="CapsuleShape3D"')]
    if trees:
        header += "\n" + t[t.index('[sub_resource type="CapsuleShape3D"'):t.index('[sub_resource type="StyleBoxLine"')]
    header += "\n" + t[t.index('[sub_resource type="Animation"'):
                       t.index('[sub_resource type="Gradient" id="Gradient_jks6h"')]
    town.write_text(
        header + '\n[node name="TownScene" type="Node3D"]\nscript = ExtResource("1_gxe8p")\n'
        + t[t.index('[node name="WorldEnvironment"'):t.index('[node name="DirectionalLight3D"')]
        + t[t.index('[node name="DirectionalLight3D"'):t.index('[node name="Lamps"')]
        + t[t.index('[node name="InstancePos"'):t.index('[node name="GameUI"' if trees else '[node name="Trees"')]
        + t[t.index('[node name="GameUI"'):t.index("\n[node ", back)]
        + t[t.index('[node name="CarUI"'):t.index("\n[node ", speed)]
        + t[t.index('[connection signal="pressed" from="CarUI'):t.index("[editable")]
        + '\n[editable path="TownModel"]\n'
    )
    script = town.with_suffix(".gd")
    s = script.read_text()
    script.write_text(
        s[:s.index("@onready")] + s[s.index("var mood :="):s.index("# Only assigned")]
        + s[s.index("func setup"):s.index("\t%WorldEnvironment")]
        + "\n\n" + s[s.index("func _ready"):s.index("\tcontrols_sheet.hide()")]
        + "\n\n" + s[s.index("func set_mood"):s.index("\n\tif compatibility_light:", s.index("func set_mood"))]
        + s[s.index("\n\tif is_inside_tree():"):]
    )
    # Preserve the complete vehicle, both headlights, and all three camera modes.
    for name in ("car_base.tscn", "vehicle.gd", "follow_camera.gd"):
        shutil.copy2(original / "vehicles" / name, project / "vehicles" / name)


def compare_turbo(rows, captured, out):
    def samples(lines, tag):
        return [list(map(float, line.split()[1:])) for line in lines if line.startswith(tag)]

    ref, native = (samples(lines, "BOOST ") for lines in (rows, captured))
    keys, replay = (samples(lines, "KEY ") for lines in (rows, captured))
    assert len(ref) == len(native) == 8 and len(keys) == len(replay) == 10
    distances = []
    for tick, a, b in zip((3, 6, 12, 15, 18, 30, 60, 90), ref, native):
        assert len(a) == len(b) == 10 and a[0] == b[0] == tick
        assert abs(a[1] - b[1]) < 0.001 and abs(a[2] - b[2]) < 4, (a, b)
        # Compare the approach separately from the launch off the ramp.
        delta = math.dist(a[3:5], b[3:5])
        assert delta < (0.05 if tick <= 30 else 0.2 if tick == 60 else 0.7), (a, b)
        assert abs(a[5] - b[5]) < (0.15 if tick <= 30 else 1.3), (a, b)
        distances.append(delta)
    assert native[-1][2] == 0 and native[-1][1] > native[-2][1]
    # process_frame runs before AnimationPlayer. Compare at identical clip
    # times instead of comparing the phase of the 120 and 60 Hz render loops.
    def compare_pose(a, b, eps):
        assert abs(a[1] - b[1]) < eps, (a, b)
        for x, y in zip(a[2:], b[2:]):
            assert all(abs((int(x) >> k & 255) - (int(y) >> k & 255)) <= 1
                       for k in (0, 8, 16, 24)), (a, b)

    for ms, a, b in zip((0, 25, 50, 100, 125, 200, 250, 290, 300, 325), keys, replay):
        assert len(a) == len(b) == 4 and a[0] == b[0] == ms
        compare_pose(a, b, 1e-6)
    for row in native[:-1]:
        key = next(k for k in replay if k[0] == round(row[0] * 1000 / 60) % 300)
        compare_pose(row[5:9], key, 1e-5)
    report = dict(columns="frame charge force_x x y vx rotation font outline elapsed".split(),
                  godot=ref, app1=native, xy_error_m=distances,
                  animation=dict(columns=["ms", "rotation", "font", "outline"], godot=keys, app1=replay))
    (out / "boost.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Turbo OK · desvio XY a 1 s e 1,5 s (m)", distances[-2:])


def compare_audio(rows, captured, out):
    def samples(lines):
        return [list(map(float, line.split()[1:])) for line in lines if line.startswith(("AUDIO ", "CLIP "))]

    ref, native = samples(rows), samples(captured)
    assert len(ref) == len(native) == 8, (ref, native)
    for a, b in zip(ref, native):
        assert len(a) == len(b) and a[0] == b[0], (a, b)
        if len(a) == 5:
            assert abs(a[1] - b[1]) < 0.01 and a[4] == b[4] == 1, (a, b)
        start = 2 if len(a) == 5 else 1
        assert max(abs(x-y) for x, y in zip(a[start:], b[start:])) < .0002, (a, b)
    (out / "audio.json").write_text(json.dumps(dict(godot=ref, app1=native), indent=2))


def compare_environment(rows, captured, out):
    def samples(lines):
        return [list(map(float, line.split()[1:])) for line in lines if line.startswith("ENV ")]

    ref, native = samples(rows), samples(captured)
    assert len(ref) == len(native) == 5, (ref, native)
    for mode, a, b in zip((3, 0, 1, 2, 3), ref, native):
        assert len(a) == len(b) == 10 and a[0] == b[0] == mode, (a, b)
        assert all(abs((int(x) >> k & 255) - (int(y) >> k & 255)) <= 1
                   for x, y in zip(a[1:6], b[1:6]) for k in (0, 8, 16, 24)), (a, b)
        assert max(abs(x-y) for x, y in zip(a[6:], b[6:])) < 1e-5, (a, b)
    (out / "environment.json").write_text(json.dumps(dict(godot=ref, app1=native), indent=2))


def compare_city(ref, actual):
    assert len(ref) == len(actual) == 3
    errors = []
    for a, b, mood in zip(ref, actual, (3, 1, 1)):
        assert len(a) == len(b) == 4 and a[0] == b[0] == mood
        delta = math.dist(a[1:], b[1:])
        assert delta < 0.05, (a, b, delta)
        errors.append(delta)
    assert actual[0][1:] == actual[1][1:] == actual[2][1:]
    print("Truck Portal OK · três viagens, maior desvio a 1 s (m)", max(errors))
    return errors


def mood_fixture(original, work, out):
    """Replay the actual radio group and independent checkbox without the town loader."""
    project = work / "mood"
    project.mkdir()
    scene = (original / "car_select/car_select.tscn").read_text()
    group = scene[scene.index('[sub_resource type="ButtonGroup"'):scene.index('[sub_resource type="StyleBoxFlat"')]
    root = scene[scene.index('[node name="CarSelect"'):scene.index('[node name="CarContainer"')]
    panel = scene[scene.index('[node name="MoodPanel"'):scene.index('[node name="Audio"')]
    (project / "main.tscn").write_text(
        '[gd_scene format=3]\n[ext_resource type="Script" path="res://main.gd" id="1_jrgrs"]\n'
        + group + root + panel
        + '[node name="Separator" type="HSeparator" parent="."]\n'
        'offset_left = 187.0\noffset_top = 510.0\noffset_right = 837.0\noffset_bottom = 514.0\n'
    )
    (project / "project.godot").write_text(
        'config_version=5\n[application]\nconfig/name="MoodPanel"\nrun/main_scene="res://main.tscn"\n'
        '[display]\nwindow/size/viewport_width=1024\nwindow/size/viewport_height=600\n'
    )
    shutil.copy2(FIXTURE / "mood.gd", project / "main.gd")
    shutil.copy2(FIXTURE / "mood_reference.gd", project / "oracle.gd")
    replay = work / "panel"
    replay.mkdir()
    verify("mood", project, replay)
    for name in ("panel", "selected"):
        save_frame(replay / (name + ".raw"))
        shutil.copy2(replay / (name + ".png"), out)


def run(cmd, work):
    result = subprocess.run(cmd, cwd=work, text=True, capture_output=True, timeout=100)
    if result.returncode or "ERROR:" in result.stderr or "runtime error:" in result.stderr:
        raise RuntimeError(result.stdout[-600:] + result.stderr[-2200:])
    return result.stdout.splitlines()


def compare(ref, actual):
    assert len(ref) == len(actual) == 12
    errors = []
    for a, b in zip(ref, actual):
        assert len(a) == len(b) == 11 and all(map(math.isfinite, a + b))
        assert a[0] == b[0] and a[9] == b[9] == 4
        # Different solvers. Compare travel, speed and signed RPM independently.
        delta = [math.dist(a[1:4], b[1:4]), abs(math.hypot(*a[4:7]) - math.hypot(*b[4:7])),
                 abs(a[7]-b[7]), abs(a[8]-b[8]), abs(a[10]-b[10])]
        assert all(value < limit for value, limit in zip(delta, (1.3, 0.25, 0.02, 1, 8))), (a, b, delta)
        errors.append(delta)
    for rows in (ref, actual):
        assert rows[1][6] > 5 and rows[2][7] > .2 and rows[5][1] > 4
        assert rows[-1][6] < -8 and rows[-1][10] < -400
    print("Truck Drive OK · desvios máximos (m, m/s, rad, N, rpm)", list(map(max, zip(*errors))))
    return errors


def still_bundle(work, bundle, app, original=False):
    """Relink the generated APP1 with the fixed-step capture driver."""
    from platforms.godot.aot import spatial

    driver = work / "inspect/still.cpp"
    shutil.copy2(FIXTURE / ("contact.cpp" if original else "still.cpp"), driver)
    if original:
        model = driver.parent / "model.inc"
        saved = model.read_text()
        model.write_text("#define C3D_TIRE_DIAGNOSTIC 1\n" + saved)
    include = Path(os.getenv("CELEROS_ROOT", ROOT.parent / "CelerOS")) / "tools/native/common"
    target = work / "still.clrn"
    try:
        spatial.link(driver, include, target, bullet_kib=1024 if original else 896)
    finally:
        if original:
            model.write_text(saved)
    with zipfile.ZipFile(bundle) as game, zipfile.ZipFile(bundle.with_stem(bundle.stem + "-still"), "w") as diag:
        for entry in game.infolist():
            data = target.read_bytes() if entry.filename == app + "/main.clrn" else game.read(entry)
            diag.writestr(entry, data)


def test(work, local, out, all_targets, original_only, city=False, still=False, trees=False, fit_wheels=False):
    original = work / "original"
    download(original, local)
    out.mkdir(exist_ok=True, parents=True)
    export = [sys.executable, ROOT / "platforms/godot/export.py"]
    if original_only:
        project, app = work / "truck-town", "NTruckTown"
        original.rename(project)
        profile = dict(version=1, runtime="app1", android_renderer="mobile",
                       touch="turn_left,turn_right,cycle_camera:boost,reverse,toggle_headlights",
                       compact_runtime=True,
                       scale=4, bullet_kib=1024, sd_assets=True, fast_paint=True,
                       triangle_budget=12000, raster_triangles=12000)
        if fit_wheels:
            profile["wheel_visual_contact"] = True
        (project / "c3d.export.json").write_text(json.dumps(profile, indent=2) + "\n")
    elif city:
        project, app = work / "truck-portal", "NTruckPortal"
        city_fixture(original, project, trees)
    else:
        mood_fixture(original, work, out)
        project, app = work / "truck-drive", APP
        drive_fixture(original, project)
    with zipfile.ZipFile(out / (project.name + "-godot.zip"), "w", zipfile.ZIP_DEFLATED) as source:
        for file in sorted(project.rglob("*")):
            if file.is_file():
                source.write(file, file.relative_to(project))
    godot = [os.getenv("GODOT", "godot"), "--headless", "--path", project]
    run([*godot, "--import"], work)
    scene = "original_reference.gd" if original_only else "city_reference.gd" if city else "reference.gd"
    rows = run([*godot, "--fixed-fps", "120", "--script", FIXTURE / scene], work)
    tag = "VEHICLE " if original_only else "CITY " if city else "REF "
    ref = [list(map(float, line.split()[1:])) for line in rows if line.startswith(tag)]
    # Exercise the same saved defaults that ship with the editable project.
    args = [*export, project]
    env = dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect"))
    if not city and not original_only:
        args += ["--native-app", "--touch", TOUCH]
        env.update(C3D_APP_COMPACT="1", C3D_APP_SCALE="4", C3D_APP_BULLET_KIB="896",
                   C3D_APP_SD_ASSETS="1")
    bundle = out / (project.name + ".zip")
    if all_targets:
        args += ["--all", out]
        if not city and not original_only:
            args += ["--android-renderer", "mobile"]
    else:
        args += ["--zip", bundle]
    subprocess.run(args, env=env, check=True, timeout=600)

    with zipfile.ZipFile(bundle) as z:
        assert z.testzip() is None and not any(name.endswith(".js") for name in z.namelist())
        assert json.loads(z.read(app + "/app.json"))["main"] == "main.clrn"
        assert z.read(app + "/main.clrn")[112:116] == b"APP1"
        assert z.read(app + "/assets.bin") == (work / "inspect/assets.bin").read_bytes()
        if city or original_only:
            assert z.read(app + "/assets1.bin") == (work / "inspect/assets1.bin").read_bytes()
            for part in (work / "inspect").glob("sound*.bin"):
                assert z.read(app + "/" + part.name) == part.read_bytes()
    if still:
        still_bundle(work, bundle, app, original_only)
    driver = "original.cpp" if original_only else "city.cpp" if city else "replay.cpp"
    replay = build_replay(work, FIXTURE / driver)
    captured = run([replay], work)
    if original_only:
        actual = [list(map(float, line.split()[1:])) for line in captured if line.startswith(tag)]
        assert len(ref) == len(actual) == 3
        errors = []
        # The two articulated vehicles spawn against the house. Restoring
        # two-sided mesh contacts or adding rebound during recovery fails here.
        for i, (a, b, tolerance) in enumerate(zip(ref, actual, (0.02, 0.08, 0.04))):
            assert a[0] == b[0] == i and len(a) == len(b) == 5
            error = math.dist(a[1:4], b[1:4])
            assert error < tolerance and abs(a[4] - b[4]) < 0.01, (a, b)
            errors.append(error)
        cameras = [s for s in captured if s.startswith("CAMERA ")]
        assert len(cameras) == 9 and cameras == [s for s in rows if s.startswith("CAMERA ")], cameras

        def fades(lines):
            return [list(map(float, line.split()[1:])) for line in lines if line.startswith("FADE ")]
        expected, observed = fades(rows), fades(captured)
        assert len(expected) == len(observed) == 15
        for a, b in zip(expected, observed):
            assert math.dist(a, b) < 1e-5, (a, b)
        road, = [s.split()[1:] for s in captured if s.startswith("ROAD ")]
        contacts, airborne, low, high, mean = road
        terrain = dict(contacts=int(contacts), airborne_frames=int(airborne),
                       min_m=float(low), max_m=float(high), mean_absolute_m=float(mean))
        def route(log):
            path = [list(map(float, line.split()[1:])) for line in log if line.startswith("ROUTE ")]
            assert len(path) == 95 and all(len(p) == 4 and p[0] == i for i, p in enumerate(path))
            return [p[1:] for p in path]

        reference, replayed = route(rows), route(captured)
        distances = [math.dist(a, b) for a, b in zip(reference, replayed)]
        # The approach isolates inertia. Single-point chassis contacts can
        # then introduce yaw on the ramp and metres of drift after landing.
        assert all(math.isfinite(d) for d in distances)
        for stop, limit in ((36, 0.002), (45, 0.05), (95, 0.25)):
            peak = max(distances[:stop])
            assert peak < limit, ("Minivan", (distances.index(peak) + 1) * 8, peak, limit)
        track = dict(steps_per_sample=8, godot=reference, app1=replayed, position_errors_m=distances)
        track["max_vertical_error_m"] = max(abs(a[1] - b[1]) for a, b in zip(reference, replayed))

        def hubs(log):
            result = {}
            for line in log:
                if line.startswith("HUB "):
                    _, frame, wheel, y, hit = line.split()
                    result[int(frame), int(wheel)] = float(y), int(hit)
            assert len(result) == 95 * 4
            return result

        expected_hubs, actual_hubs = hubs(rows), hubs(captured)
        assert expected_hubs.keys() == actual_hubs.keys()
        offsets = [y - expected_hubs[key][0] for key, (y, hit) in actual_hubs.items()
                   if hit and expected_hubs[key][1]]
        assert len(offsets) > 180 and all(math.isfinite(d) for d in offsets)
        # Separate the mesh/ground error from the location of the hub.
        # A wheel can straddle an edge even when its suspension ray is exact.
        def tires(lines, centers, prefix="TIRE "):
            values = {}
            for line in lines:
                if line.startswith(prefix):
                    _, frame, wheel, offset = line.split()
                    values[int(frame), int(wheel)] = float(offset)
            assert set(values) == {key for key, (_, hit) in centers.items() if hit}
            assert all(abs(d) < 1 for d in values.values())
            return values

        stock, native = tires(rows, expected_hubs), tires(captured, actual_hubs)
        tread = tires(captured, actual_hubs, "TREAD ")
        assert len(tread) == terrain["contacts"]
        if fit_wheels:
            assert min(tread.values()) > -.005, min(tread.items(), key=lambda p: p[1])
        def shell_clearance(lines):
            heights = [float(s.split()[2]) for s in lines if s.startswith("SHELL ")]
            assert len(heights) == 95 and all(math.isfinite(h) and abs(h) < 4 for h in heights)
            return dict(min_m=min(heights), worst_frame=heights.index(min(heights)),
                        below_5mm=sum(h < -.005 for h in heights), samples=heights)

        track["shell"] = dict(godot=shell_clearance(rows), app1=shell_clearance(captured))
        track["tread"] = dict(fit=fit_wheels, min_m=min(tread.values()), max_m=max(tread.values()),
                              below_5mm=sum(v < -.005 for v in tread.values()),
                              mean_penetration_m=sum(max(0,-v) for v in tread.values())/len(tread),
                              samples=[[i,j,d] for (i,j), d in sorted(tread.items())])
        gaps = [native[key] - stock[key] for key in stock if key in native]
        track["tire_plane"] = dict(shared_contacts=len(gaps), min_godot_m=min(stock.values()),
                                   min_app1_m=min(native.values()), max_app1_m=max(native.values()),
                                   max_error_m=max(map(abs, gaps)), mean_error_m=sum(map(abs, gaps))/len(gaps),
                                   samples=[[i, j, stock.get((i,j)), native.get((i,j))]
                                            for i,j in sorted(stock.keys() | native.keys())])
        track["wheel_height"] = dict(shared_contacts=len(offsets),
                                     contact_disagreements=sum(expected_hubs[k][1] != actual_hubs[k][1]
                                                               for k in actual_hubs),
                                     min_m=min(offsets), max_m=max(offsets),
                                     mean_absolute_m=sum(map(abs, offsets)) / len(offsets))
        for raw in work.glob("*.raw"):
            save_frame(raw)
            shutil.copy2(raw.with_suffix(".png"), out)
        (out / "original.json").write_text(json.dumps(dict(godot=ref, app1=actual,
            position_errors_m=errors, cameras=cameras, fades=observed, terrain=terrain, route=track), indent=2))
        return
    if city:
        compare_audio(rows, captured, out)
        compare_environment(rows, captured, out)
        compare_turbo(rows, captured, out)
        expected = [line for line in rows if line.startswith("HUD ")]
        hud = [line for line in captured if line.startswith("HUD ")]
        assert len(expected) == 24 and expected == hud, (expected, hud)
        assert all(unit in hud[k] for k, unit in zip((0, 6, 12, 18), ("m/s", "km/h", "mph", "m/s")))
        (out / "speedometer.txt").write_text("\n".join(hud) + "\n")
    actual = [list(map(float, line.split())) for line in captured
              if not line.startswith(("HUD ", "BOOST ", "KEY ", "ENV ", "AUDIO ", "CLIP "))]
    errors = (compare_city if city else compare)(ref, actual)
    for raw in work.glob("*.raw"):
        save_frame(raw)
        shutil.copy2(raw.with_suffix(".png"), out)
    (out / ("city.json" if city else "reference.json")).write_text(json.dumps(dict(godot=ref, app1=actual, errors=errors), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, help="Raiz do checkout godot-demo-projects")
    parser.add_argument("--output", type=Path, default=ROOT / "build/truck-town")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--original", action="store_true", help="Validar o projeto original com os três veículos")
    mode.add_argument("--city", action="store_true", help="Montar a minivan pelo menu na cidade original")
    parser.add_argument("--fit-wheels", action="store_true", help="Ajustar a malha dos pneus ao piso no APP1 de --original")
    parser.add_argument("--still", action="store_true", help="Pausar a minivan no pouso (--original) ou com turbo (--city)")
    parser.add_argument("--trees", action="store_true", help="Incluir as cinco árvores e colisões originais em --city")
    parser.add_argument("--all", action="store_true", help="Gerar também Linux, Windows e Android")
    args = parser.parse_args()
    if args.fit_wheels and not args.original:
        parser.error("--fit-wheels requer --original")
    if args.still and not (args.city or args.original):
        parser.error("--still requer --city ou --original")
    if args.trees and not args.city:
        parser.error("--trees requer --city")
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp), args.local, args.output.resolve(), args.all, args.original, args.city, args.still, args.trees, args.fit_wheels)
