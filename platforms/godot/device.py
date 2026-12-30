"""Ponte do editor para o celerctl instalado. Nenhum token pertence ao projeto."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def executable(sdk=None):
    explicit = os.getenv("CELERCTL")
    if explicit:
        path = Path(explicit).expanduser()
    else:
        root = os.getenv("CELEROS_ROOT") or os.getenv("CELEROS_DIR") or sdk
        path = Path(root).expanduser()/"tools/celerctl.py" if root else None
        if not path or not path.is_file():
            found = shutil.which("celerctl")
            path = Path(found) if found else None
    if not path or not path.is_file():
        raise ValueError("Defina CELERCTL com o caminho do celerctl ou CELEROS_ROOT com o SDK.")
    return [sys.executable, str(path)] if path.suffix == ".py" else [str(path)]


def run(command, *args, timeout=25):
    # info pode conter dados pessoais. Entregar somente o diagnostico da etapa.
    try:
        result = subprocess.run([*command, *args], capture_output=True, text=True,
                                errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"celerctl {args[0]} indisponivel ou sem resposta. Confira a conexao.") from exc
    if result.returncode:
        if "No module named 'serial'" in result.stderr:
            raise ValueError("Instale pyserial no Python indicado por C3D_PYTHON.")
        if args[0] == "sd-check":
            if result.returncode == 2:
                raise ValueError("Atualize o celerctl para usar sd-check.")
            if "verificacao FALHOU" in result.stderr or "falha na releitura" in result.stderr:
                raise ValueError("Falha na releitura do microSD. Suspenda as gravacoes e confira o cartao.")
        if args[:2] == ("apps","install"):
            raise ValueError("Instalacao interrompida. Confira o microSD e a conexao. Confira a instalacao antes de repetir.")
        raise ValueError(f"Falha no celerctl {args[0]}. Confira a porta, o pareamento e o microSD.")
    return result.stdout


def devices(command):
    ports = []
    for line in run(command,"devices").splitlines():
        fields = line.split()
        if len(fields)<3 or "|guition-s31|" not in line:
            continue
        if fields[1]=="wifi" and not line.endswith("(pareado)"):
            continue
        if fields[0] not in ports:
            ports.append(fields[0])
    return ports


class Device:
    def __init__(self, command, port, name, manifest):
        if not port or not port.strip() or port.startswith("-") or any(c in port for c in "\r\n\0"):
            raise ValueError("Escolha uma porta USB ou um IP pareado.")
        if (not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", name) or
                manifest.get("name") != name or not manifest.get("packageName")):
            raise ValueError("Pasta ou identificador de pacote invalido.")
        self.command = [*command, "-p", port]
        self.name = name
        self.manifest = manifest
        self.folder = "/sd/apps/" + name

    def check(self):
        info = json.loads(run(self.command, "info"))
        if (not isinstance(info, dict) or info.get("board") != "guition-s31" or
                info.get("sd") not in (True, 1) or not isinstance(info.get("api"), int) or
                info["api"] < max(62, self.manifest.get("api", 0))):
            raise ValueError("Requer Guition S31 com microSD montado e API compativel com o jogo.")

    def check_storage(self):
        self.check()
        result = run(self.command, "sd-check", timeout=60)
        if not all(re.search(rf"^SD OK: {n} bytes relidos, CRC32 [0-9a-f]{{8}}$", result, re.M)
                   for n in (16, 8209)):
            raise ValueError("O celerctl nao confirmou as duas releituras do microSD.")
        return "microSD conferido com 16 e 8209 bytes. O jogo nao foi reiniciado."

    def _directory(self, parent, name):
        # FAT ignora maiusculas. Nunca tratar uma pasta ambigua como vazia.
        entries = run(self.command, "ls", parent).splitlines()
        matches = [e for e in entries if e.lstrip("/").casefold() == name.casefold()]
        if matches and matches != ["/" + name]:
            raise ValueError(f"Conflito de nome em {parent}/{name}. Nada alterado.")
        return bool(matches)

    def _pull(self, remote):
        log = run(self.command, "apps","pull",self.name,str(remote),timeout=900)
        if not any(line.startswith("baixado: "+self.folder+" -> ") for line in log.splitlines()):
            raise ValueError("Nao foi possivel confirmar a leitura da pasta do microSD.")

    def _generated_world(self):
        # Ao voltar para JS, só permitir a poda do módulo identificado pela
        # exportação anterior. Um arquivo homônimo ou alterado bloqueia a troca.
        with tempfile.TemporaryDirectory(prefix="c3d-modulo-") as tmp:
            remote = Path(tmp)/self.name
            self._pull(remote)
            source = (remote/"scenes.js").read_text()
            if not source.startswith("module.exports=") or not source.endswith(";\n"):
                return False
            data = json.loads(source[len("module.exports="):-2])
            digest = hashlib.sha256((remote/"world.bin").read_bytes()).hexdigest()
            return isinstance(data, dict) and data.get("native2d") is True and data.get("world_sha256")==digest

    def transfer(self, app, install, *, allow_oversize=False):
        files = {f.name for f in app.iterdir() if f.is_file() and not f.is_symlink()}
        entry = self.manifest.get("main", "main.js")
        if (app.is_symlink() or app.name != self.name or not {"app.json", entry} <= files or
                len(files)!=len(list(app.iterdir())) or json.loads((app/"app.json").read_text())!=self.manifest):
            raise ValueError("Confira o pacote completo gerado para a S31.")
        # A compilacao pode levar tempo. Revalidar antes da primeira escrita.
        self.check()
        if self._directory("/local/apps", self.name):
            raise ValueError("Existe uma copia na memoria interna com o mesmo nome. Confira o destino.")
        if self._directory("/sd", "apps") and self._directory("/sd/apps", self.name):
            entries = set(run(self.command,"ls",self.folder).splitlines())
            extra = entries - files
            if entries and "app.json" not in entries:
                raise ValueError("Pasta sem manifesto. Confira o destino no microSD.")
            if "app.json" in entries:
                previous = json.loads(run(self.command, "cat", self.folder+"/app.json"))
                if not isinstance(previous, dict) or previous.get("packageName") != self.manifest["packageName"]:
                    raise ValueError("Outro pacote ocupa a pasta da S31. Nada alterado.")
                if (install and extra=={"world.bin"} and "scenes.js" in entries and
                        "native" in previous.get("requires", []) and "native" not in self.manifest.get("requires", []) and
                        self.manifest["packageName"].startswith("local.c3d.") and self._generated_world()):
                    extra.clear()
            if extra:
                raise ValueError("Pasta com arquivos fora do pacote. Nada removido: "+", ".join(sorted(extra)[:4]))
        elif not install:
            raise ValueError("O aplicativo ainda nao esta instalado no microSD.")
        if install:
            # Somente projetos validados para microSD que excedem os limites da Loja.
            flags = ["--pula-lint"] if allow_oversize else []
            # celerctl filtra componentes do caminho INTEIRO, inclusive as
            # pastas acima do app. Uma lista vazia faria a poda da cópia boa.
            ignored = {".dev", "_dev", "native", ".git"}
            with tempfile.TemporaryDirectory(prefix="c3d-pacote-") as tmp:
                source = app
                if ignored.intersection(app.parts) or ignored.intersection(app.resolve().parts):
                    source = Path(tmp) / self.name
                    if ignored.intersection(source.resolve().parts):
                        raise ValueError("Use TMPDIR fora de native, _dev, .dev ou .git.")
                    shutil.copytree(app, source)
                log = run(self.command, "apps", "install", "--sd", *flags, "--run", str(source), timeout=900)
            confirmation = f"instalado: {self.folder} ({len(files)} arquivos, {len(files)} verificados)"
            if confirmation not in log.splitlines() or "abrindo: "+self.name not in log.splitlines():
                raise ValueError("O celerctl nao confirmou todos os arquivos e o pedido de abertura. Confira a instalacao.")
            return f"{len(files)} arquivos verificados. Abertura solicitada na S31."
        with tempfile.TemporaryDirectory(prefix="c3d-leitura-") as tmp:
            remote = Path(tmp)/self.name
            self._pull(remote)
            changed = files ^ {f.name for f in remote.iterdir()}
            changed.update(name for name in files if not (remote/name).is_file() or
                           (remote/name).read_bytes()!=(app/name).read_bytes())
            if changed:
                raise ValueError("Arquivos diferentes na placa: "+", ".join(sorted(changed)[:6]))
        return f"{len(files)} arquivos identicos no microSD. O jogo nao foi reiniciado."
