"""Gera copias de bancada do Atol e da grade. Nao instala nem modifica o jogo."""
import argparse
from itertools import groupby
import json
from pathlib import Path
import sys
import tempfile
import zipfile

from atol_cases import combat, ROUTE, RETURN, expedition, foundry, grade

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.build import build


def instrument(archive, target, plan, coarse=False):
    files = {"main.js", "app.json", "c3d.bin", "models.bin", "c3d.js", "models.js", "orbit.js"}
    with zipfile.ZipFile(archive) as z:
        for i in range(1, 8):
            if any(Path(e).name == f"models{i}.bin" for e in z.namelist()):
                files.add(f"models{i}.bin")
        if len(z.namelist()) != len(files) or {Path(e).name for e in z.namelist()} != files:
            raise ValueError("Use o ZIP completo gerado para o Atol ou a grade")
        target.mkdir(parents=True, exist_ok=True)
        if any(p.name not in files | {"meter.js"} or p.is_symlink() for p in target.iterdir()):
            raise ValueError(f"Pasta de bancada contem arquivos inesperados: {target}")
        for entry in z.namelist():
            name = Path(entry).name
            if name != "main.js":
                (target / name).write_bytes(z.read(entry))
            else:
                script = z.read(entry).decode()
    manifest = json.loads((target / "app.json").read_text())
    manifest.update(name=target.name, packageName="local.c3d." + target.name.lower())
    (target / "app.json").write_text(json.dumps(manifest, indent=2))
    (target / "meter.js").write_bytes(Path(__file__).with_name("atol_meter.js").read_bytes())
    # O jogo de producao nao contem codigo de benchmark. Reusar o controle,
    # scripts e rasterizador originais, alterando so a origem do gesto e o relogio.
    def inject(anchor, replacement):
        nonlocal script
        if script.count(anchor) != 1:
            raise ValueError("Confira main.js: " + anchor)
        script = script.replace(anchor, replacement)

    inject("while (true) {", 'var meter = require("meter")(S, ' + json.dumps(plan) + ');\n        while (meter.begin()) {')
    if "if (scene.prewarm" in script:
        inject("if (scene.prewarm", "var warmStart = S.micros(); if (scene.prewarm")
        inject("last = S.millis();", "var warmUs = S.micros() - warmStart; last = S.millis();")
        inject("level = next;", "meter.transition(next); level = next;")
    if coarse:
        inject("pixelScale: 2", "pixelScale: 4")
    step = "" if any("us" in phase or "live" in phase for phase in plan) else " dt = 20;"
    inject("points = S.getTouches();", "S.getTouches(); points = meter.points(dt);" + step)
    inject("if (!(g.flags & 4))", "meter.sample(g); if (!(g.flags & 4))")
    inject("if (g) g.close();", """if (g) g.close();
    if (meter) {
        for (var i = 0; i < 30 && !S.getTouches().length; i++) {
            meter.report();
            S.delay(2000);
        }
    }""")
    if "if (scene.prewarm" in script:
        inject("meter.report();", "meter.report(warmUs);")
    (target / "main.js").write_text(script)
    print(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--grade", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--combate", action="store_true", help="Enfrentar os tres corsarios com o delta real")
    mode.add_argument("--combate-fixo", action="store_true", help="Repetir combat() com passo de 20 ms por quadro")
    mode.add_argument("--rota-fixa", action="store_true", help="Repetir ROUTE sem a espera no porto, a 20 ms por quadro")
    mode.add_argument("--ciclo", action="store_true", help="Ciclo solar completo em navegacao com delta real")
    mode.add_argument("--volta", action="store_true", help="Incluir oeste e entrega da carga")
    mode.add_argument("--praia", action="store_true", help="Isolar a entrada, a coleta e a oficina no Farol")
    mode.add_argument("--praia-real", action="store_true", help="Coleta e oficina com o delta do jogo")
    mode.add_argument("--ilha", action="store_true", help="Desembarcar, fabricar, instalar motor e voltar")
    mode.add_argument("--pedreira", action="store_true", help="Continuar ate a Pedreira e instalar o pulso")
    mode.add_argument("--real", action="store_true", help="Pilotar por tempo com o delta do jogo")
    mode.add_argument("--real4", action="store_true", help="Repetir --real em 256 x 150 (apenas pacotes antigos sem c3d_atmosphere)")
    args = parser.parse_args()
    base = ROOT / "build/atol-s31"
    plan = [dict(name="porto", frames=180),
            dict(name="rota", frames=sum(n for n, _, _ in ROUTE), route=ROUTE)]
    name = "AtolBench"
    if args.praia or args.praia_real or args.ilha or args.pedreira:
        segments = [("ilha", expedition())]
        if args.praia or args.praia_real:
            trace = expedition(False)
            segments = [("cais", trace[:6]), ("coleta", trace[6:220]), ("oficina", trace[220:])]
        if args.pedreira:
            extra = foundry()[len(segments[0][1]):]
            dock = extra.index([190, 530])
            segments.extend([("canal", extra[:dock]), ("pedreira", extra[dock:])])
        plan = []
        for phase, trace in segments:
            moves = [[len(list(group)), *(point or [])] for point, group in groupby(trace)]
            plan.append(dict(name=phase, frames=len(trace), moves=moves))
        if args.praia_real:
            # Aguardar o desembarque por quadros, depois reproduzir por tempo.
            for phase in plan[1:]:
                del phase["frames"]
                phase["live"] = True
        name = "AtolBrisa" if args.praia or args.praia_real else "AtolIlhaBench"
    elif args.combate or args.combate_fixo:
        trace = combat()
        moves = [[len(list(group)), *(point or [])] for point, group in groupby(trace)]
        if args.combate_fixo:
            plan = [dict(name="duelo", frames=len(trace), moves=moves)]
            name = "AtolDuelo"
        else:
            plan = [dict(name="combate", live=True, moves=moves)]
            name = "AtolNaval"
    elif args.rota_fixa:
        plan = [plan[1]]
        name = "AtolRota"
    elif args.real or args.real4:
        plan = [dict(name="real4" if args.real4 else "real", us=plan[1]["frames"] * 20000, route=ROUTE)]
        name = "AtolRealBench"
    elif args.ciclo:
        route = ROUTE + RETURN
        plan = [dict(name="ciclo", us=sum(n for n, _, _ in route) * 20000, route=route)]
        name = "AtolCiclo"
    elif args.volta:
        plan.append(dict(name="oeste", frames=sum(n for n, _, _ in RETURN), route=RETURN))
        name = "AtolPlusBench"
    instrument(args.zip, base / name, plan, args.real4)
    if args.grade:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"grade.zip"
            build(grade(), False, path=out)
            # Uma pequena orbita em vaivem forca a reprojecao sem sair da grade.
            moves = [[1, 200, 300]] + [[1, x, 300] for _ in range(90) for x in (210, 212)]
            instrument(out, base / "GradeBench", [dict(name="grade", frames=360),
                                                  dict(name="orbita", frames=len(moves), moves=moves)])
