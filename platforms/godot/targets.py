"""Exportações nativas com presets descartáveis e templates do Godot instalado."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys

if __package__:
    from .import_compat import import_project
else:
    from import_compat import import_project

PLATFORMS = {
    "linux": ("Linux", ".x86_64"),
    "windows": ("Windows Desktop", ".exe"),
    "android": ("Android", ".apk"),
}


def native(project, output, target, godot, android_renderer=None, touch=None):
    project = Path(project).resolve()
    if not (project / "project.godot").is_file():
        raise ValueError("Informe a pasta que contém project.godot.")
    platform, suffix = PLATFORMS[target]
    output = Path(output).resolve()
    if output.suffix.lower() != suffix:
        raise ValueError("Use um destino " + suffix)
    options = "binary_format/embed_pck=true"
    flag = "--export-release"
    env = os.environ.copy()
    if target == "android":
        # Apenas builds de teste. Chaves de distribuição pertencem ao projeto.
        flag = "--export-debug"
        package = re.sub("[^a-z0-9]", "", project.name.lower())
        options = f"""package/unique_name="local.c3d.g{package}"
architectures/arm64-v8a=true
architectures/x86_64=true
gradle_build/use_gradle_build=false"""
        if "JAVA_HOME" not in env and shutil.which("javac"):
            env["JAVA_HOME"] = str(Path(shutil.which("javac")).resolve().parents[1])
    with tempfile.TemporaryDirectory(prefix="c3d-native-") as tmp:
        work = Path(tmp) / "project"
        if work.is_relative_to(project):
            raise ValueError("Escolha TMPDIR fora do projeto")
        shutil.copytree(project, work, ignore=shutil.ignore_patterns(".git", ".godot", ".venv"))
        (work / "export_presets.cfg").write_text(f'''[preset.0]
name="C3D"
platform="{platform}"
runnable=true
export_filter="all_resources"
include_filter="LICENSE,LICENSE.md,LICENSE.txt"
exclude_filter=""
export_path=""

[preset.0.options]
{options}
''')
        if target == "android":
            if touch:
                sides = [[s.strip() for s in group.split(",")] if group else [] for group in touch.split(":")]
                actions = [s for side in sides for s in side]
                if (len(sides) != 2 or not actions or any(len(side)>4 for side in sides)
                        or len(set(actions)) != len(actions) or not all(actions)):
                    raise ValueError("Use até quatro ações de toque distintas de cada lado.")
                if __package__:
                    from .touch_art import android
                else:
                    from touch_art import android
                centers = android(work, sides)
                template = Path(__file__).with_name("touch_android.gd.in").read_text()
                template = template.replace("__C3D_CENTERS__", json.dumps(centers))
                with (work/"c3d_touch_pad.gd").open("x") as pad:
                    pad.write(template.replace("__C3D_SIDES__",json.dumps(sides,ensure_ascii=False)))
                settings = (work / "project.godot").read_text()
                with (work/"project.godot").open("a") as config:
                    # A fixed desktop viewport may be larger than the phone.
                    # Preserve any authored stretch mode or target override.
                    if (re.search(r"(?m)^\s*window/size/viewport_width\s*=", settings)
                        and not re.search(r"(?m)^\s*window/stretch/mode(?:\.|\s*=)", settings)):
                        config.write('\n[display]\nwindow/stretch/mode="canvas_items"\n')
                        if not re.search(r"(?m)^\s*window/stretch/aspect(?:\.|\s*=)", settings):
                            config.write('window/stretch/aspect="expand"\n')
                    config.write('\n[autoload]\nC3DTouchPad="*res://c3d_touch_pad.gd"\n')
            with (work / "project.godot").open("a") as config_file:
                config_file.write("\n[rendering]\ntextures/vram_compression/import_etc2_astc=true\n")
                if android_renderer:
                    for suffix in ("", ".mobile", ".android"):
                        config_file.write(
                            f"renderer/rendering_method{suffix}={json.dumps(android_renderer)}\n"
                        )
        if target == "android" and sys.platform.startswith("linux"):
            version = subprocess.check_output([godot, "--version"], text=True).split(".")
            settings = f"editor_settings-{version[0]}.{version[1]}.tres"
            config = Path(env.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "godot" / settings
            dest_config = Path(tmp) / "config" / "godot" / settings
            dest_config.parent.mkdir(parents=True)
            content = (
                config.read_text()
                if config.is_file()
                else ('[gd_resource type="EditorSettings" format=3]\n\n[resource]\n')
            )
            sdk = env.get("ANDROID_HOME") or env.get("ANDROID_SDK_ROOT") or Path.home() / "Android/Sdk"
            # Um editor recém-aberto preenche caminhos padrão antes de instalar os SDKs.
            # Usar a alternativa local só se o executável existir. Manter configurações
            # válidas escolhidas pelo usuário e editar exclusivamente a cópia temporária.
            for key, value, probe in (
                ("java_sdk_path", env.get("JAVA_HOME"), "bin/javac"),
                ("android_sdk_path", sdk, "platform-tools/adb"),
                ("debug_keystore", Path.home() / ".android/debug.keystore", ""),
            ):
                prop = "export/android/" + key
                match = re.search("^" + prop + " = (.*)$", content, re.M)
                if not value or not (Path(value) / probe).is_file():
                    continue
                replacement = prop + " = " + json.dumps(str(value))
                if not match:
                    content += "\n" + replacement + "\n"
                else:
                    configured = json.loads(match[1])
                    if not configured or (probe and not (Path(configured) / probe).is_file()):
                        content = content[: match.start()] + replacement + content[match.end() :]
            dest_config.write_text(content)
            env["XDG_CONFIG_HOME"] = str(dest_config.parent.parent)
        cmd = [godot, "--headless", "--path", work]
        dest = Path(tmp) / output.name
        for action in (["--import"], [flag, "C3D", dest]):
            proc = import_project(cmd, env, 600) if action[0] == "--import" else subprocess.run(
                [*cmd, *action],
                env=env,
                timeout=600,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            errors = [line for line in proc.stdout.splitlines() if "ERROR:" in line]
            if any("ERROR: No project icon specified." in line for line in errors):
                print("Aviso: projeto sem ícone, usando o padrão do Godot.")
                errors = [line for line in errors if "ERROR: No project icon specified." not in line]
            if proc.returncode or "SCRIPT ERROR:" in proc.stdout or (action[0] != "--import" and errors):
                raise ValueError(proc.stdout)
        if not dest.is_file() or not dest.stat().st_size:
            raise ValueError(f"Godot não gerou {dest.name}")
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dest, output)
        print(platform, flag, output)
