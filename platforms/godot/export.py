"""Exportar um projeto Godot confiavel, sem instalar o addon no projeto original."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from . import export_options
else:
    import export_options

ROOT = Path(__file__).resolve().parents[2]
ADDON = ROOT / "examples/godot/addons/c3d"
PRESET = """[preset.0]
name="CelerOS S31"
platform="CelerOS S31"
runnable=false
export_filter="all_resources"
include_filter=""
exclude_filter=""
export_path=""

[preset.0.options]
c3d/compress_zip=true
c3d/scene=""
"""


def export(project, destination=None, godot="godot", check=False, deploy=None, touch=None, physics_2d=None,
           options=None):
    project = Path(project).resolve()
    if not (project / "project.godot").is_file():
        raise ValueError("Informe a pasta que contem project.godot.")
    if destination:
        destination = Path(destination).resolve()
        if destination.suffix.lower() != ".zip":
            raise ValueError("Escolha um destino .zip")
        destination.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, C3D_ROOT=str(ROOT))
    export_options.configure(env, export_options.load(project) if options is None else options)
    if physics_2d == "script" and env.get("C3D_NATIVE_APP") == "1":
        raise ValueError("APP1 não aceita --physics-2d script")
    if physics_2d:
        env["C3D_PHYSICS_2D"] = physics_2d
    if touch is not None:
        env["C3D_TOUCH"] = touch
    with tempfile.TemporaryDirectory(prefix="c3d-") as tmp:
        work = Path(tmp) / "project"
        if work.is_relative_to(project):
            raise ValueError("Escolha TMPDIR fora do projeto")
        shutil.copytree(project, work, ignore=shutil.ignore_patterns(".git", ".godot", ".venv"))
        # The child inherits the resolved profile, including unsaved editor
        # choices. Do not apply the saved version a second time.
        (work / export_options.FILENAME).unlink(missing_ok=True)
        addon = work / "addons/c3d"
        if addon.exists():
            if not (addon / "plugin.cfg").is_file():
                raise ValueError("A pasta addons/c3d ja esta em uso.")
            shutil.rmtree(addon)
        shutil.copytree(ADDON, addon)
        # Configuracao descartavel. Nao carregar plugins do editor alheios a exportacao.
        with (work / "project.godot").open("a") as f:
            f.write('\n[editor_plugins]\nenabled=PackedStringArray("res://addons/c3d/plugin.cfg")\n')
        (work / "export_presets.cfg").write_text(PRESET)
        cmd = [godot, "--headless", "--path", work]
        # O editor pode devolver zero mesmo se o addon nao compilar. Nessa
        # situacao a CLI nao chega a chamar SceneTree.quit().
        imported = subprocess.run(
            [*cmd, "--import"],
            env=env,
            timeout=300,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        # Um tema global pode apontar para texturas ainda não importadas.
        # Após a primeira indexação, confirmar em um processo limpo.
        if (
            not imported.returncode
            and "ERROR:" in imported.stdout
            and "res://.godot/imported/" in imported.stdout
        ):
            imported = subprocess.run(
                [*cmd, "--import"],
                env=env,
                timeout=300,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
        if imported.returncode or "SCRIPT ERROR:" in imported.stdout:
            print(imported.stdout, file=sys.stderr)
            raise ValueError("Falha ao importar o projeto no Godot.")
        if "ERROR:" in imported.stdout or "WARNING:" in imported.stdout:
            print(imported.stdout, file=sys.stderr)
        if destination:
            args = ["--export-release", "CelerOS S31", destination]
        elif deploy:
            args = ["-s", "addons/c3d/cli.gd", "--", "--deploy", deploy]
        else:
            args = ["-s", "addons/c3d/cli.gd", "--", "--check" if check else "--preview"]
        subprocess.run([*cmd, *args], env=env, check=True, timeout=300)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument(
        "--touch",
        metavar="ESQUERDA:DIREITA",
        help="Ações do InputMap separadas por vírgula para cada lado da tela. Use + para ações simultâneas em APP1 e Android.",
    )
    parser.add_argument(
        "--physics-2d", choices=("script", "native"), help="Física do CelerOS 2D, em JS ou CLRN experimental"
    )
    parser.add_argument("--native-app", action="store_true", help="Compilar scripts e árvore 2D ou 3D com Bullet para APP1 (S31)")
    parser.add_argument("--gdnc", type=Path, help="Executável do compilador GDNC, ativa --native-app")
    parser.add_argument("--godot", default="godot")
    parser.add_argument("--options-json", help=argparse.SUPPRESS)
    parser.add_argument(
        "--android-renderer",
        choices=("mobile", "gl_compatibility"),
        help="Substituir o renderizador só no APK de teste",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    from targets import PLATFORMS, native

    for target in PLATFORMS:
        mode.add_argument("--" + target, type=Path)
    mode.add_argument(
        "--all", type=Path, metavar="PASTA", help="Exportar CelerOS, Linux, Windows e Android (debug)"
    )
    mode.add_argument("--deploy", metavar="PORTA")
    mode.add_argument("--preview", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--zip", type=Path)
    args = parser.parse_args()
    if args.android_renderer and not (args.android or args.all):
        parser.error("--android-renderer requer --android ou --all")
    try:
        selected = next((t for t in PLATFORMS if getattr(args, t)), None)
        options = {} if selected in ("linux", "windows") else export_options.load(args.project, args.options_json)
        if args.all or selected == "android":
            args.android_renderer = args.android_renderer or options.get("android_renderer") or None
        android_touch = args.touch if args.touch is not None else options.get("touch") or None
        if args.native_app or args.gdnc:
            if selected or args.physics_2d == "script":
                parser.error("--native-app requer um destino CelerOS sem física JS")
            os.environ["C3D_NATIVE_APP"] = "1"
            if args.gdnc:
                os.environ["GDNC"] = shutil.which(str(args.gdnc)) or str(args.gdnc.resolve())
        if selected and args.physics_2d:
            parser.error("--physics-2d requer uma exportação CelerOS")
        if selected and selected != "android" and args.touch is not None:
            parser.error("--touch requer uma exportação CelerOS ou Android")
        if args.all:
            if args.all.resolve().is_relative_to(args.project.resolve()):
                raise ValueError("Escolha uma saída fora do projeto.")
            base = args.project.resolve().name
            failures = []
            for target in ["celeros", *PLATFORMS]:
                try:
                    if target == "celeros":
                        export(
                            args.project,
                            args.all / (base + ".zip"),
                            args.godot,
                            touch=args.touch,
                            physics_2d=args.physics_2d,
                            options=options,
                        )
                    else:
                        native(
                            args.project,
                            args.all / (base + PLATFORMS[target][1]),
                            target,
                            args.godot,
                            args.android_renderer,
                            android_touch if target == "android" else None,
                        )
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    failures.append(f"{target}: {error}")
            if failures:
                raise ValueError("\n".join(failures))
        elif selected:
            native(args.project, getattr(args, selected), selected, args.godot, args.android_renderer, android_touch)
        else:
            export(args.project, args.zip, args.godot, args.check, args.deploy, args.touch, args.physics_2d, options)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"C3D: {error}")
