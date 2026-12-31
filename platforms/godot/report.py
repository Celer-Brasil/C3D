"""Diagnósticos que só o Python conhece entram no relatório do exportador."""

import json
import os
from pathlib import Path

# Cabeçalho e rastro do Godot: a linha do erro fica, o restante é ruído.
NOISE = ("Godot Engine", "   at:", "GDScript backtrace", "       [")


def note(message, key="warnings"):
    """Acrescentar um aviso do Python ao relatorio (C3D_REPORT)."""
    path = os.environ.get("C3D_REPORT")
    if not path:
        return
    target = Path(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
        if not isinstance(data, dict):
            data = {}
        known = data.get(key, [])
        data[key] = [*known, *(line for line in message.splitlines() if line and line not in known)]
        target.write_text(json.dumps(data, indent="\t", ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, AttributeError):
        pass


def failure(message):
    """Acrescentar ao relatório (C3D_REPORT) as linhas úteis de uma falha da CLI.

    O exportador grava os erros do lado do Godot. Os limites do 3D e os
    diagnósticos do perfil 2D nascem no Python e só apareciam no texto do log."""
    path = os.environ.get("C3D_REPORT")
    if not path:
        return
    target = Path(path)
    lines = [line.strip() for line in message.splitlines()]
    lines = [line for line in lines if line and not line.startswith(NOISE)]
    try:
        data = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
        if not isinstance(data, dict):
            data = {}
        errors = data.get("errors", [])
        data["errors"] = [*errors, *(line for line in lines if line not in errors)]
        target.write_text(json.dumps(data, indent="\t", ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, AttributeError):
        # O relatório é um extra. A falha real é a da exportação, que segue.
        pass
