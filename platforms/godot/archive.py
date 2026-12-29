"""Pacote deterministico com uma pasta de aplicativo CelerOS para microSD."""
import os
from pathlib import Path
import tempfile
import zipfile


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
