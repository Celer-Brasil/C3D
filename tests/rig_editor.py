"""Exercise both EditorPlugin entry points in disposable Godot 4.8 projects."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FIXED = ROOT/"platforms/godot/addons/c3d_fixed"
GENERAL = ROOT/"examples/godot/addons/c3d"


def check(project, addon, source):
    shutil.copytree(addon, project/"addons"/addon.name)
    probe = project/"addons/probe"
    probe.mkdir()
    shutil.copyfile(ROOT/"tests/rig_editor.gd", probe/"probe.gd")
    (probe/"plugin.cfg").write_text(
        '[plugin]\nname="Rig test"\ndescription="Test"\nauthor="C3D"\n'
        'version="1.0"\nscript="probe.gd"\n')
    (project/"project.godot").write_text(
        'config_version=5\n[application]\nconfig/name="C3D Rig Test"\n'
        '[editor_plugins]\nenabled=PackedStringArray('
        f'"res://addons/{addon.name}/plugin.cfg","res://addons/probe/plugin.cfg")\n'
        '[rendering]\nrenderer/rendering_method="gl_compatibility"\n')
    env = dict(os.environ, RIG_ZIP=str(source), XDG_CONFIG_HOME=str(project/".config"),
               XDG_DATA_HOME=str(project/".data"))
    env.pop("RIG_CAPTURE", None)
    result = subprocess.run(["godot", "--headless", "--editor", "--quit-after", "100"],
                            cwd=project, env=env, capture_output=True, text=True, timeout=90)
    log = result.stdout + result.stderr
    assert result.returncode == 0 and "RIGTEST OK" in log, log
    assert "ERROR:" not in log and "leaked" not in log, log
    if addon == FIXED:
        subprocess.run(["godot", "--headless", "--quit-after", "5", "-s",
                        "addons/c3d_fixed/convert_animation.gd", "--", str(source),
                        "res://novo.tscn", "Sprint_Shield_Loop", "res://reference.tres"],
                       cwd=project, env=env, check=True, timeout=45)
        # The editor adds a resource UID on the first line.
        assert (project/"corrida.tres").read_bytes().splitlines()[1:] == (
            project/"reference.tres").read_bytes().splitlines()[1:]
    print("OK:", addon.name, "preview, playback, invalidation, saved scene and clip")


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve(strict=True)
    for plugin in [FIXED, GENERAL]:
        with tempfile.TemporaryDirectory() as directory:
            check(Path(directory), plugin, path)
