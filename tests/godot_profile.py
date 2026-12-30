"""Instrumentar uma cópia do pacote Canvas 2D para medir a execução local na S31."""

import argparse
import json
from pathlib import Path
import zipfile

HERE = Path(__file__).resolve().parent


def patch(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Trecho do runtime diferente do esperado: {old}")
    return source.replace(old, new)


def instrument(source):
    source = patch(source, "var fixed=data.physics2d", "var perf=data.$perf, fixed=data.physics2d")
    source = patch(source, "var count=1;", "var phase=System.millis(),count=1;")
    source = patch(
        source, "for (var step=0;step<count;step++) {", "for (var step=0;step<count;step++) { perf.steps++;"
    )
    source = patch(
        source,
        "var changed=world && !tree.paused && world.step();",
        "var w0=System.millis(), changed=world && !tree.paused && world.step();perf.areas+=System.millis()-w0;",
    )
    source = patch(
        source,
        "if (gdInput) gdInput.physicsStep=null;",
        "perf.physics+=System.millis()-phase;phase=System.millis();if (gdInput) gdInput.physicsStep=null;",
    )
    source = patch(
        source,
        "var offset=[0,0];",
        "perf.idle+=System.millis()-phase;phase=System.millis();var offset=[0,0];",
    )
    source = patch(
        source,
        "if (gdInput) gdInput.end(count);",
        "perf.draw+=System.millis()-phase;if (gdInput) gdInput.end(count);",
    )
    if "function refreshBodies()" in source:
        source = patch(
            source, "function refreshBodies() {", "function refreshBodies() {var b0=System.millis();"
        )
        source = patch(
            source,
            "            sync(b);\n        }\n    }\n    proto.get_gravity",
            "            sync(b);\n        }\n        perf.sync+=System.millis()-b0;\n    }\n    proto.get_gravity",
        )
        source = source.replace(
            "proto.move_and_slide=function () {", "proto.move_and_slide=function () {var m0=System.millis();"
        )
        if "function nativeWorld(" in source:
            source = patch(
                source, "return !!n.$slideCount;", "perf.motion+=System.millis()-m0;return !!n.$slideCount;"
            )
        source = patch(
            source, "return n.$slides.length>0;", "perf.motion+=System.millis()-m0;return n.$slides.length>0;"
        )
    return source


def lifecycle(source):
    """Cronometrar o percurso de troca de grade sem instrumentar o pacote jogável."""
    for key, call in (
        ("script", "scripts[n.script](n);"),
        ("wire", "wire(n);"),
        (
            "free",
            "if (pendingFree.length) releaseQueued();"
            if "function releaseQueued()" in source
            else "while (pendingFree.length) destroy(pendingFree.pop());",
        ),
    ):
        source = patch(
            source,
            call,
            "{var t" + key + "=System.millis();" + call + "perf." + key + "+=System.millis()-t" + key + ";}",
        )
    source = patch(
        source,
        "return make(def,null,template);",
        "var tmake=System.millis(),instance=make(def,null,template);"
        "perf.make+=System.millis()-tmake;perf.nodes++;return instance;",
    )
    add = next(
        line.strip() for line in source.splitlines() if line.strip().startswith("add_child:function (")
    )
    source = patch(source, add, add + "var tadd=System.millis();")
    source = patch(
        source,
        "        },\n        remove_child:function (child) {",
        "            perf.add+=System.millis()-tadd;\n        },\n        remove_child:function (child) {",
    )
    return source


def canvas(tree, draw):
    """Medir a travessia sem incluir o custo das chamadas ao renderizador."""
    for name, call in [
        ("visit", "visit(tree.current_scene,offset[0],offset[1],draw);"),
        ("index", "if (data.retained) indexButtons();"),
        ("record", "draw(n,x,y,angle);"),
    ]:
        tree = patch(
            tree,
            call,
            "{var start"
            + name
            + "=System.millis();"
            + call
            + "perf."
            + name
            + "+=System.millis()-start"
            + name
            + ";}",
        )
    draw = patch(
        draw,
        "function stamp(im,x,y,sx,sy,w,h) {",
        """function stamp(im,x,y,sx,sy,w,h) {
        var start=S.millis();
        copyTexture(im,x,y,sx,sy,w,h);
        data.$perf.copy+=S.millis()-start;
        data.$perf.copies++;
    }
    function copyTexture(im,x,y,sx,sy,w,h) {""",
    )
    return tree, draw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    timing = parser.add_mutually_exclusive_group()
    timing.add_argument("--steps", type=int, default=8)
    timing.add_argument("--realtime", action="store_true", help="Avançar pelo relógio da S31, como no jogo")
    timing.add_argument("--mines", action="store_true", help="Percurso fixo de interface do Campo Minado")
    timing.add_argument(
        "--lifecycle", action="store_true", help="Medir instâncias, sinais e liberação do Campo Minado"
    )
    timing.add_argument("--canvas", action="store_true", help="Medir o desenho de grades do Campo Minado")
    parser.add_argument("--frames", type=int, default=48)
    parser.add_argument("--click", type=float, nargs=2, metavar=("X", "Y"))
    args = parser.parse_args()
    args.mines = args.mines or args.lifecycle or args.canvas
    with zipfile.ZipFile(args.archive) as archive:
        files = {Path(info.filename).name: archive.read(info) for info in archive.infolist()}
    name = json.loads(files["app.json"])["name"]
    if not name.isalnum() or min(args.steps, args.frames) < 1:
        raise ValueError("Confira o pacote e os parâmetros")
    if args.mines and (name != "GMinesweeper" or args.click or args.frames != 48):
        raise ValueError("Use --mines com o pacote GMinesweeper sem --click ou --frames")
    app = args.output / name
    app.mkdir(parents=True, exist_ok=False)
    tree = instrument(files["tree.js"].decode())
    if args.mines:
        tree = tree.replace("Math.random()", "data.$random()")
    if args.lifecycle:
        tree = lifecycle(tree)
    if args.canvas:
        tree, draw = canvas(tree, files["draw.js"].decode())
        files["draw.js"] = draw.encode()
    files["tree.js"] = tree.encode()
    source = files["main.js"].decode()
    start = source.index('        tree=require("tree")')
    end = source.index("    } catch (e)", start)
    body = (
        (HERE / ("godot_profile_mines.js" if args.mines else "godot_profile.js"))
        .read_text()
        .replace("/*CONFIG*/{}", json.dumps(vars(args) | {"archive": None, "output": None}))
    )
    files["main.js"] = (source[:start] + body + source[end:]).encode()
    for path, content in files.items():
        (app / path).write_bytes(content)
    print(app)


if __name__ == "__main__":
    main()
