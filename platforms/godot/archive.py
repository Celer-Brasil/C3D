"""Pacote deterministico com uma pasta de aplicativo CelerOS para microSD."""
import json
import os
from pathlib import Path
import tempfile
import zipfile


def validate_app1(app):
    """Validate the package in staging, before replacing a ZIP or deploying."""
    files = {p.name: p for p in app.iterdir()}
    for name, path in files.items():
        if path.is_symlink() or not path.is_file() or path.suffix.lower() in {".js", ".gd", ".gdc"}:
            raise ValueError(f"APP1: arquivo incompatível no pacote: {name}")
    if not {"main.clrn", "app.json"} <= files.keys():
        raise ValueError("APP1 requer app.json e main.clrn")
    manifest = json.loads(files["app.json"].read_text(encoding="utf-8"))
    requires = manifest.get("requires") if isinstance(manifest, dict) else None
    if not isinstance(requires, list) or "native" not in requires or manifest.get("main") != "main.clrn":
        raise ValueError("APP1 requer entrada main.clrn e requisito native em app.json")
    with files["main.clrn"].open("rb") as stream:
        header = stream.read(128)
        if len(header) < 128 or header[:4] != b"CLRN" or header[112:116] != b"APP1" or not stream.read(1):
            raise ValueError("main.clrn não contém um aplicativo CLRN APP1")


def archive(app, path, store=False):
    """Publica o pacote completo apenas depois da compilacao e da leitura de volta."""
    path = Path(path).absolute()
    if path.suffix.lower()!=".zip" or path.resolve().is_relative_to(app.resolve()):
        raise ValueError("Escolha um arquivo ZIP fora da pasta do app")
    files = sorted(app.iterdir())
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        dest = Path(temp)/path.name
        with zipfile.ZipFile(dest,"w") as bundle:
            for file in files:
                entry = zipfile.ZipInfo(app.name+"/"+file.name)
                entry.external_attr = 0o100644 << 16
                bundle.writestr(entry,file.read_bytes(),compress_type=zipfile.ZIP_STORED if store else zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(dest) as bundle:
            for file in files:
                if bundle.read(app.name+"/"+file.name)!=file.read_bytes():
                    raise ValueError("Conteudo divergente: "+file.name)
        os.replace(dest,path)
    print("C3D ZIP OK:",len(files),"arquivos em",path)
