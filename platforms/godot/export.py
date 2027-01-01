"""Exportar um projeto Godot confiavel, sem instalar o addon no projeto original."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from . import export_options
    from .import_compat import import_project
else:
    import export_options
    from import_compat import import_project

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


def imported_project(project, work, shared=None):
    """Mirror an already imported project for read-only SceneTree export.

    Never start the editor/importer on linked resources. The UID and script
    caches are private to this invocation, as is user://.
    """
    cache = project / ".godot"
    if not (cache / "imported").is_dir() or not (cache / "global_script_class_cache.cfg").is_file():
        raise ValueError("Execute godot --headless --import no projeto antes de --imported.")
    (work / "addons").mkdir(parents=True)
    (work / ".godot").mkdir()
    for item in project.iterdir():
        if item.name == "project.godot":
            shutil.copyfile(item, work / item.name)
        elif not item.name.startswith(".") and item.name not in ("addons", "build", "export", export_options.FILENAME):
            (work / item.name).symlink_to(item)
    for item in cache.iterdir():
        dest = work / ".godot" / item.name
        if item.name == "imported":
            dest.symlink_to(item)
        elif item.is_file():
            shutil.copyfile(item, dest)
    if (project / "addons").is_dir():
        for item in (project / "addons").iterdir():
            if item.name == "c3d":
                continue
            if shared and item.name.startswith("godot_"):
                original = Path(shared).resolve() / item.name.replace("_", "-") / "addons" / item.name
                if original.is_dir():
                    item = original
            (work / "addons" / item.name).symlink_to(item)
    shutil.copytree(ADDON, work / "addons/c3d")


def export(project, destination=None, godot="godot", check=False, deploy=None, touch=None, physics_2d=None,
           options=None, report=None, imported=False):
    project = Path(project).resolve()
    if not (project / "project.godot").is_file():
        raise ValueError("Informe a pasta que contem project.godot.")
    if destination:
        destination = Path(destination).resolve()
        if destination.suffix.lower() != ".zip":
            raise ValueError("Escolha um destino .zip")
        destination.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, C3D_ROOT=str(ROOT))
    if report:
        # O addon e o Python fundem erros, avisos, runtime e otimizacoes neste JSON.
        env["C3D_REPORT"] = str(Path(report).resolve())
    export_options.configure(env, export_options.load(project) if options is None else options)
    if physics_2d not in (None, "native"):
        raise ValueError("O suporte a física JS foi encerrado. A S31 usa APP1.")
    if touch is not None:
        env["C3D_TOUCH"] = touch
    with tempfile.TemporaryDirectory(prefix="c3d-") as tmp:
        work = Path(tmp) / "project"
        if work.is_relative_to(project):
            raise ValueError("Escolha TMPDIR fora do projeto")
        if imported:
            imported_project(project, work, env.get("GODOT_ADDONS"))
            env["XDG_DATA_HOME"] = str(work.parent / "user")
            args = (["--zip", destination] if destination else ["--deploy", deploy] if deploy
                    else ["--check" if check else "--preview"])
            subprocess.run([godot, "--headless", "--path", work, "-s", "addons/c3d/cli.gd", "--", *args],
                           env=env, check=True, timeout=600)
            return
        shutil.copytree(project, work, ignore=shutil.ignore_patterns(".git", ".godot", ".venv", ".build"))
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
        imported = import_project(cmd, env)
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


def devices():
    """Portas das Guition S31 ao alcance do celerctl, para o diálogo de deploy."""
    sys.path.insert(0, str(ROOT))
    from platforms.godot import device

    return device.devices(device.executable(ROOT.parent / "CelerOS"))


def android_tools(godot_version, env=None, home=None):
    """Conferir o que --android e --all precisam alem das ferramentas do CelerOS.
    Devolve (nome, pronto, detalhe, dica) para cada item. Nao instala nada."""
    env = os.environ if env is None else env
    home = Path.home() if home is None else Path(home)
    tools = []

    def add(name, ok, detail, hint):
        tools.append((name, bool(ok), detail, "" if ok else hint))

    jdk = env.get("JAVA_HOME")
    javac = Path(jdk) / "bin/javac" if jdk and (Path(jdk) / "bin/javac").is_file() else None
    found = shutil.which("javac", path=env.get("PATH"))
    javac = javac or (Path(found) if found else None)
    if javac:
        jdk = str(javac.resolve().parents[1])
        try:
            proc = subprocess.run([str(javac), "-version"], capture_output=True, text=True, timeout=30)
            major = int((proc.stdout + proc.stderr).split()[1].split(".")[0].rstrip("+"))
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            major = 0
        add("JDK", major >= 17, f"{jdk} (javac {major or 'sem versao'})",
            "O Godot 4.8 exporta para Android com JDK 17 ou mais novo: instale um e ponha javac no PATH ou defina JAVA_HOME.")
    else:
        add("JDK", False, "javac fora do PATH e JAVA_HOME sem bin/javac",
            "Instale um JDK 17 ou mais novo e ponhe javac no PATH, ou defina JAVA_HOME.")
    sdk = Path(env.get("ANDROID_HOME") or env.get("ANDROID_SDK_ROOT") or home / "Android/Sdk")
    if (sdk / "platform-tools/adb").is_file():
        def versions(folder):
            found = sorted(p.name for p in (sdk / folder).glob("*") if p.is_dir()) if (sdk / folder).is_dir() else []
            return ", ".join(found) or "nenhuma"
        build, platforms = versions("build-tools"), versions("platforms")
        add("SDK Android", "nenhuma" not in (build, platforms), f"{sdk}: build-tools {build}; platforms {platforms}",
            "Faltam Build-Tools ou Platforms: instale pelo Android Studio (SDK Manager) ou pelo sdkmanager.")
    else:
        add("SDK Android", False, f"{sdk} sem platform-tools/adb",
            "Instale o Android SDK (Platform-Tools, Build-Tools e Platforms) e defina ANDROID_HOME.")
    keystore = home / ".android/debug.keystore"
    add("Keystore de debug", keystore.is_file(), str(keystore) if keystore.is_file() else "ausente",
        "So para o APK de teste: no editor do Godot, em Editor Settings > Export > Android, crie um debug keystore.")
    if sys.platform == "win32":
        data = Path(env.get("APPDATA") or home / "AppData/Roaming") / "Godot/export_templates"
    elif sys.platform == "darwin":
        data = home / "Library/Application Support/Godot/export_templates"
    else:
        data = Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "godot/export_templates"
    # O Godot guarda os modelos numa pasta com o nome da versao: 4.8.stable.
    folder = ".".join(godot_version.split(".")[:3])
    apk = data / folder / "android_debug.apk"
    add("Templates Android", apk.is_file(), str(apk) if apk.is_file() else f"{data / folder} sem android_debug.apk",
        f"No editor do Godot, em Editor > Manage Export Templates, instale os da versao {folder}.")
    return tools


def gdnc_tool(gdnc, godot_version, env=None, home=None):
    """Compilador GDNC para GDScript em APP1. Procura na ordem
    --gdnc, a variavel GDNC, o PATH e a pasta do instalador. Devolve
    (nome, pronto, detalhe, dica), como android_tools."""
    env = os.environ if env is None else env
    home = Path.home() if home is None else Path(home)
    hint = "Para GDScript no APP1, instale o GDNC da mesma versao do Godot e ponha o gdnc no PATH ou defina GDNC."
    found = [Path(gdnc)] if gdnc else []
    found += [Path(env["GDNC"])] if env.get("GDNC") else []
    on_path = shutil.which("gdnc", path=env.get("PATH"))
    found += [Path(on_path)] if on_path else []
    for pattern in ("gdnc/*/toolchain/gdnc", "gdnc/*/bin/gdnc"):
        found += sorted((Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "godot").glob(pattern), reverse=True)
    exe = next((p for p in found if p.is_file() and os.access(p, os.X_OK)), None)
    if exe is None:
        return "GDNC", False, "gdnc fora do PATH, sem GDNC e sem --gdnc", hint
    version, code = [], 1
    try:
        proc = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=30)
        version, code = (proc.stdout + proc.stderr).strip().splitlines()[0].split("."), proc.returncode
    except (OSError, IndexError, subprocess.SubprocessError):
        pass
    # So vale o GDNC do mesmo Godot: o bytecode muda entre versoes do editor.
    editor = godot_version.split(".")[:2]
    same = version[:2] == editor and code == 0
    return ("GDNC", same, f"{exe} ({'.'.join(version) or 'sem versao'})",
            "" if same else f"O GDNC e da versao {'.'.join(version[:2]) or 'desconhecida'} e o editor e {godot_version}: "
                            "instale o GDNC da mesma versao do Godot.")


def doctor(godot="godot", gdnc=None):
    """Conferir cada ferramenta do caminho de exportação e dizer o que falta instalar."""
    import importlib.util
    import shutil
    sys.path.insert(0, str(ROOT))
    from platforms.godot import device
    from platforms.godot.build import sdk_path, toolchain

    checks = []

    def check(name, ok, detail, hint=""):
        checks.append(bool(ok))
        print(f"{'OK    ' if ok else 'FALTA '} {name:<20} {detail}" + (f"\n{'':<27}-> {hint}" if hint and not ok else ""))

    def version(executable):
        return subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=30).stdout.strip()

    editor = shutil.which(godot)
    editor_version = version(editor) if editor else ""
    check("Godot 4.8", editor and editor_version.startswith("4."), editor_version or "fora do PATH",
          "Instale o Godot 4.8 ou passe --godot CAMINHO.")
    node = shutil.which(os.environ.get("C3D_NODE", "node"))
    node_version = version(node) if node else ""
    check("Node 18+", bool(re.search(r"^v(\d+)", node_version)) and int(re.search(r"^v(\d+)", node_version)[1]) >= 18,
          node_version or "fora do PATH", "Instale o Node.js 18 ou mais novo.")
    pillow = importlib.util.find_spec("PIL") is not None
    check("Pillow", pillow, "Pillow" if pillow else "módulo PIL ausente", "pip install -r requirements.txt")
    sdk = sdk_path()
    check("SDK CelerOS", sdk, sdk or "tools/native/build_core.py ausente", "Defina CELEROS_ROOT com o caminho do CelerOS.")
    riscv = toolchain()
    check("Toolchain RISC-V", riscv, "riscv32-esp-elf-gcc" if riscv else "GCC do ESP-IDF ausente",
          "Instale o ESP-IDF v6 e ative o ambiente com export.sh.")
    try:
        ports = device.devices(device.executable(sdk))
        board = f"{len(ports)} S31 ao alcance: {' '.join(ports)}" if ports else "celerctl presente, nenhuma S31 conectada"
    except (ValueError, OSError) as error:
        ports, board = None, str(error)
    check("celerctl", ports is not None, board, "Somente para instalar pela USB ou Wi-Fi: pyserial no Python do celerctl.")
    compiler = shutil.which("c++")
    check("Compilador C++", compiler, compiler or "c++ ausente", "Instale g++ 11 ou mais novo para a prévia e o --check.")
    check(*gdnc_tool(gdnc, editor_version))
    print(f"C3D DOCTOR: {sum(checks)}/{len(checks)} ferramentas prontas")
    # O destino Android de --android e --all passa pelo exportador do Godot: precisa
    # de mais quatro itens. Eles nao impedem os outros destinos.
    tools = android_tools(editor_version)
    for name, ok, detail, hint in tools:
        print(f"{'OK    ' if ok else 'FALTA '} {name:<20} {detail}" + (f"\n{'':<27}-> {hint}" if hint else ""))
    print(f"C3D DOCTOR: Android para --android e --all: {sum(ok for _, ok, _, _ in tools)}/{len(tools)} itens prontos")
    return all(checks)


def main(args, parser, PLATFORMS, native):
    if args.android_renderer and not (args.android or args.all):
        parser.error("--android-renderer requer --android ou --all")
    selected = next((t for t in PLATFORMS if getattr(args, t)), None)
    options = {} if selected in ("linux", "windows") else export_options.load(args.project, args.options_json)
    if args.all or selected == "android":
        args.android_renderer = args.android_renderer or options.get("android_renderer") or None
    android_touch = args.touch if args.touch is not None else options.get("touch") or None
    if selected and (args.native_app or args.gdnc):
        parser.error("--gdnc e --native-app requerem um destino CelerOS")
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
        failures, matrix = [], {}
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
                        report=args.report.with_name(args.report.stem + "-celeros.json") if args.report else None,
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
                matrix[target] = "OK"
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                matrix[target] = "FALHOU"
                failures.append(f"{target}: {error}")
        # Uma linha com todos os destinos, para o editor e a CI lerem de uma vez.
        print("C3D ALL: " + "  ".join(f"{name} {state}" for name, state in matrix.items()))
        if failures:
            raise ValueError("\n".join(failures))
    elif selected:
        native(args.project, getattr(args, selected), selected, args.godot, args.android_renderer, android_touch)
    else:
        export(args.project, args.zip, args.godot, args.check, args.deploy, args.touch, args.physics_2d, options,
               args.report, args.imported)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--imported", action="store_true", help="S31 com os recursos já importados pelo Godot")
    parser.add_argument("project", type=Path, nargs="?", help="pasta com project.godot")
    parser.add_argument(
        "--touch",
        metavar="ESQUERDA:DIREITA",
        help="Ações do InputMap separadas por vírgula para cada lado da tela. Use + para ações simultâneas em APP1 e Android.",
    )
    parser.add_argument(
        "--physics-2d", choices=("native",), help=argparse.SUPPRESS
    )
    parser.add_argument("--native-app", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--gdnc", type=Path, help="Compilador de GDScript para a S31 (APP1)")
    parser.add_argument("--godot", default="godot")
    parser.add_argument("--options-json", help=argparse.SUPPRESS)
    parser.add_argument("--report", type=Path, metavar="JSON",
                        help="gravar erros, avisos, perdas na S31 e otimizações automáticas deste destino")
    parser.add_argument("--devices", action="store_true",
                        help="listar as portas das Guition S31 ao alcance do celerctl e sair")
    parser.add_argument("--doctor", action="store_true",
                        help="conferir Godot, Node, SDK CelerOS, toolchain RISC-V, celerctl, o que --android pede e o GDNC, e sair")
    parser.add_argument(
        "--android-renderer",
        choices=("mobile", "gl_compatibility"),
        help="Substituir o renderizador só no APK de teste",
    )
    mode = parser.add_mutually_exclusive_group()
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
    try:
        if args.devices:
            for port in devices():
                print(port)
        elif args.doctor:
            sys.exit(0 if doctor(args.godot, args.gdnc) else 1)
        else:
            if args.project is None or not any(
                getattr(args, name) for name in ("all", "deploy", "preview", "check", "zip", *PLATFORMS)
            ):
                parser.error("informe o projeto e um destino: --zip, --check, --preview, --deploy, --all, "
                             "--linux, --windows ou --android")
            main(args, parser, PLATFORMS, native)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # Um relatório com várias linhas (as recusas do APP1, por exemplo) mantém
        # o prefixo em cada uma.
        sys.exit("\n".join("C3D: " + line if line else line for line in str(error).splitlines()))
