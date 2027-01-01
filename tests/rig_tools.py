"""Run with the local Quaternius UAL2 Source ZIP or its Unreal-Godot/UAL2.glb."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.fixed import articulated
from modelkit import write_pack


def run(project, script, *args, reject=False):
    result = subprocess.run(["godot", "--headless", "--quit-after", "8", "-s", script, "--", *args],
                            cwd=project, capture_output=True, text=True, timeout=90)
    output = result.stdout + result.stderr
    assert "SCRIPT ERROR" not in output, output
    if reject:
        assert result.returncode == 1, output
    else:
        assert result.returncode == 0 and "ERROR:" not in output, output
    return output


def test_ual2(source, project):
    addon = Path("addons/c3d_fixed")
    shutil.copytree(ROOT/"platforms/godot"/addon, project/addon)
    shutil.copy(ROOT/"tests/rig_tools.gd", project)
    (project/"project.godot").write_text("config_version=5\n")
    simplify, convert = addon/"simplify_rig.gd", addon/"convert_animation.gd"
    assert "Sprint_Shield_Loop" in run(project, convert, source, "--list")
    assert "Over budget" in run(project, simplify, source, "bad.tscn", reject=True)
    run(project, simplify, source, "rig.tscn", "--fit")
    run(project, convert, source, "rig.tscn", "Sprint_Shield_Loop", "run.tres")
    run(project, convert, source, "rig.tscn", "Shield_Dash", "dash.tres", "-", "30", "once")
    for clip, fps in [("NoSuchClip", "30"), ("Shield_Dash", "61")]:
        run(project, convert, source, "rig.tscn", clip, "bad.tres", "-", fps, reject=True)
    (project/"bad.json").write_text('{"bones":{"a":"pelvis","b":"pelvis"}}')
    run(project, simplify, source, "bad.tscn", "bad.json", "--fit", reject=True)
    assert not (project/"bad.tscn").exists() and not (project/"bad.tres").exists()
    run(project, "rig_tools.gd")
    # A renamed skeleton must supply its own mapping to later conversions.
    names = {"quadril": "pelvis", "peito": "spine_03", "cabeca": "Head"}
    (project/"profile.json").write_text(json.dumps({"bones": names, "forward": "+Z"}))
    run(project, simplify, source, "small.tscn", "profile.json", "--fit")
    run(project, convert, source, "small.tscn", "Sprint_Shield_Loop", "small.tres")
    paths = (project/"small.tres").read_text()
    for bone in names:
        assert f'NodePath("Esqueleto:{bone}")' in paths
    assert paths.count("/path = NodePath(") == 4
    data = json.loads((project/"actor.json").read_text())
    assert len(data["bones"]) == 16
    assert data["clips"]["run"][:2] == [15, True]
    assert data["clips"]["dash"][:2] == [30, False]
    path = project/"models.bin"
    write_pack(path, {"actor": articulated(data)})
    print("OK: 16 bones,", len(data["vertices"]), "vertices,", len(data["faces"]),
          "triangles, 2 clips,", path.stat().st_size, "bytes")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        test_ual2(Path(sys.argv[1]).resolve(strict=True), Path(directory))
