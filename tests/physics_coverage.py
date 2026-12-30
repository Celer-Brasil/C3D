"""Produce a reviewable class inventory from the actual editor's ClassDB dump.

Coverage is a manual assessment per class, never inferred from name matches.
Each row lists all names declared on that class, including missing members.
"""

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from platforms.godot.script2d import Compiler  # noqa: E402

GROUPS = {}


def group(status, names, implemented, remaining):
    for name in names.split():
        for cls in (
            [name[:-1] + "2D", name[:-1] + "3D"] if name.endswith("*") else [name]
        ):
            if cls in GROUPS:
                raise ValueError(cls)
            GROUPS[cls] = (status, implemented, remaining)


def partial(names, implemented, remaining):
    group("parcial", names, implemented, remaining)


partial(
    "CollisionObject*",
    "Filtros, RID, criação e remoção de donos, índices e múltiplas formas por dono",
    "Picking, efeito da prioridade no solver, alterações em recursos compartilhados e eventos de entrada",
)
partial(
    "PhysicsBody*",
    "Exceções, test_move com primitivas e movimento dos personagens",
    "Recuperação de sobreposições, varredura de polígonos e malhas",
)
partial(
    "RigidBody*",
    "Forças, impulsos, sono, inércia, centro de massa, CCD, integração e sinais",
    "Modos de congelamento, equivalência de CCD, ordem de integração e sono",
)
partial(
    "StaticBody*",
    "Geometria, material, filtros e esteiras com velocidade linear e angular",
    "Componente normal da velocidade em 2D e rotação com contatos múltiplos",
)
partial(
    "AnimatableBody*",
    "Transformações sincronizadas por passo ou imediatas e transporte",
    "Interpolação, escrita de componentes e transporte rotativo",
)
partial(
    "Area*",
    "Sobreposição, sinais, campos, vento para malhas, parâmetros de áudio e amortecimento",
    "Mixagem dos barramentos, reverberação, vento por face e equivalência de campos radiais",
)
partial(
    "CharacterBody*",
    "Deslizamento, ângulo de parede, controle de velocidade em rampas e transporte por piso ou parede",
    "Recuperação, encostas e plataformas rotativas, paridade de opções",
)
partial(
    "KinematicCollision*",
    "Corpo, formas, posição, normal, velocidade, deslocamento e restante",
    "Profundidade 3D, velocidade angular no ponto e múltiplos impactos",
)
partial(
    "PhysicsMaterial",
    "Atrito, restituição, rough e absorbent",
    "Compartilhamento entre instâncias, atualização de contatos antigos e limites dos solvers",
)
partial(
    "Shape*",
    "Conversão nativa, RIDs, colisão entre recursos 2D, desenho e malha de depuração",
    "Contatos múltiplos por peça, polígonos complexos e fidelidade do desenho",
)
partial(
    "CollisionShape*",
    "Pose, desativação, dimensões, geometria, direção unilateral e casco dos irmãos",
    "Edição de geometria complexa e recursos compartilhados",
)
partial(
    "CollisionPolygon*",
    "Triangulação na exportação e em execução, segmentos e extrusão",
    "Polígonos degenerados, escala e mutação por índice",
)
partial(
    "RectangleShape2D CircleShape2D BoxShape3D SphereShape3D CylinderShape3D CapsuleShape*",
    "Corpos, sondas, dimensões, mid_height de cápsula e construção para consultas",
    "Métodos geométricos, escala e margens, cápsula 2D composta",
)
partial(
    "ConvexPolygonShape*",
    "Colisor convexo, nuvens 2D, pontos e criação por RID",
    "Consultas por casco, reconstrução e limites de vértices",
)
partial(
    "ConcavePolygonShape* SegmentShape2D",
    "Arestas ou malha fixa por recurso e RID",
    "Edição em execução, limites do solver e faces traseiras",
)
partial(
    "HeightMapShape3D WorldBoundaryShape3D",
    "Plano, dados e limites da grade de altura, triangulação e criação por RID",
    "Decodificação de imagens e limite de 682 células",
)
partial(
    "WorldBoundaryShape2D",
    "Plano orientado com distância e normal em corpo estático",
    "Semiespaço aproximado por faixa finita dentro do intervalo numérico do Box2D",
)
partial(
    "SeparationRayShape*",
    "Separação em move_and_slide com comprimento e slide_on_slope",
    "Recuperação contínua, test_move e consultas avulsas",
)
partial(
    "RayCast*",
    "Origem interna, filtros, exceções, normal, ponto e forma",
    "Depuração visual e índices em malhas compostas",
)
partial(
    "ShapeCast*",
    "Varredura convexa de primitivas e exceções",
    "Frações segura e insegura distintas, cascos e contatos simultâneos",
)
partial(
    "PhysicsRayQueryParameters* PhysicsPointQueryParameters* PhysicsShapeQueryParameters*",
    "Filtros, exclusões e primitivas por objeto ou RID",
    "Transformações gerais e identidade global de objetos",
)
partial(
    "PhysicsDirectSpaceState*",
    "intersect_ray, intersect_point, intersect_shape, cast_motion, collide_shape, get_rest_info e variantes _into",
    "Pares múltiplos por forma, limites e recuperação inicial",
)
partial(
    "PhysicsDirectBodyState*",
    "Estado, integração, forças, contatos e tensor inverso 3D a partir da inércia diagonal",
    "Ordem dos callbacks e eixos principais de compostos assimétricos",
)
partial(
    "World*",
    "Espaço padrão e estado direto, RIDs locais de canvas, cenário e mapa, referências de ambiente",
    "Servidores de navegação e renderização, mudanças visuais de ambiente e mundos em múltiplos viewports",
)
partial(
    "PhysicsServer*",
    "Ciclo de RIDs, espaços filtrados, formas, juntas, estados, callbacks e contadores",
    "Parâmetros por espaço, ordem de callbacks, formas personalizadas e ponte de malha com renderização",
)
partial(
    "Joint* PinJoint* DampedSpringJoint2D GrooveJoint2D SliderJoint3D HingeJoint3D Generic6DOFJoint3D ConeTwistJoint3D",
    "Nós e RIDs, ancoragem no mundo, troca de tipo, parâmetros, limites, motores e molas",
    "Equivalência de limites, prioridade, vieses, rigidez, alvos angulares e reconexão",
)
partial(
    "PhysicsTestMotionParameters* PhysicsTestMotionResult*",
    "body_test_motion com primitivas, máscara, exclusões e resultado",
    "Recuperação, raios de separação e exclusão por ObjectID do Godot",
)
partial(
    "PhysicsCastMotionResult* PhysicsCollideShapeResult* PhysicsGetRestInfoResult* PhysicsIntersectPointResult* PhysicsIntersectRayResult* PhysicsIntersectShapeResult*",
    "Contêineres reutilizáveis das variantes _into",
    "Alocações temporárias internas, limites e paridade de campos em consultas vazias",
)
partial(
    "VehicleBody3D VehicleWheel3D",
    "Veículo por raios do Bullet, tração, direção, freios, suspensão, contato, RPM e derrapagem",
    "Reconfiguração de eixos, rodas dinâmicas, plataformas móveis e paridade numérica",
)
partial(
    "PhysicalBone2D",
    "Corpo rígido, ativação e associação ao Bone2D por caminho ou índice e junta automática na exportação",
    "Reconexão de juntas em execução e pilha de modificadores 2D",
)
partial(
    "PhysicalBone3D PhysicalBoneSimulator3D",
    "Pose do osso, corpo e RID de junta, simulação seletiva por hierarquia, exceções",
    "Skinning ponderado, propriedades de juntas em execução e mistura com animação",
)
partial(
    "SoftBody3D",
    "Malha triangular, pinos, pressão, vento, arrasto, estados, criação por RID e reutilização de malha",
    "Autocolisão, resposta bidirecional, múltiplas superfícies, normais e troca de malha de cena",
)
partial(
    "SpringArm3D",
    "Raio ou primitiva, margem, máscara, exclusões e posição dos filhos",
    "Pirâmide automática da câmera, múltiplas câmeras e composições de rotação",
)
group(
    "infraestrutura",
    "GodotPhysicsServer* PhysicsServer3DRenderingServerHandler",
    "Motores alternativos no C3D",
    "Tipos internos do Godot sem implementação direta",
)


def generate(inventory, output):
    data = json.loads(inventory.read_text())
    classes = data["classes"]
    diff = set(classes) ^ set(GROUPS)
    if diff:
        raise ValueError(f"Revisar classes divergentes no inventário {sorted(diff)}")
    # Only report gaps in the compiler's method vocabulary. A recognized
    # name alone says nothing about its implementation or overloads.
    compiler = Compiler(set(), set(), set(), set(), set(), True)
    gaps = {}
    for name, cls in classes.items():
        if GROUPS[name][0] == "infraestrutura":
            continue
        known = compiler.supported
        if name.startswith("PhysicsRayQueryParameters"):
            known = known | {"create"}  # Special constructor expression.
        gaps[name] = [
            m for m in cls["methods"] if m not in known and not m.startswith("_")
        ]
    print("Unrecognized public methods by class:", sum(map(len, gaps.values())))
    keys = ["properties", "methods", "signals"]
    with output.open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(
            [
                "editor",
                "classe",
                "base",
                "estado",
                "cobertura",
                "lacunas",
                "metodos_fora_do_vocabulario",
                "propriedades_godot",
                "metodos_godot",
                "sinais_godot",
            ]
        )
        for name, cls in sorted(classes.items()):
            writer.writerow(
                [
                    data["editor"],
                    name,
                    cls["base"],
                    *GROUPS[name],
                    " ".join(gaps.get(name, [])),
                    *(" ".join(cls[k]) for k in keys),
                ]
            )
    print(len(classes), {k: sum(len(c[k]) for c in classes.values()) for k in keys})
    print(
        {
            s: sum(1 for row in GROUPS.values() if row[0] == s)
            for s in sorted(set(row[0] for row in GROUPS.values()))
        }
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check", action="store_true", help="Comparar o editor com a matriz publicada"
    )
    parser.add_argument("inventory", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if not args.check:
        if not args.inventory or not args.output:
            parser.error("Informe o inventário JSON e o destino CSV ou use --check")
        generate(args.inventory, args.output)
        return

    tests = Path(__file__).resolve().parent
    reference = tests.parent / "docs/godot-physics-coverage.csv"
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        inventory = path / "api.json"
        # No addon, editor cache or user scene is required to inspect ClassDB.
        (path / "project.godot").write_text("config_version=5\n")
        subprocess.run(
            [
                os.getenv("GODOT", "godot"),
                "--headless",
                "--path",
                path,
                "-s",
                tests / "godot_physics_api.gd",
                "--",
                inventory,
            ],
            check=True,
            timeout=45,
        )
        generated = path / "coverage.csv"
        generate(inventory, generated)

        def rows(file):
            with file.open(encoding="utf-8", newline="") as src:
                return {row["classe"]: row for row in csv.DictReader(src)}

        actual, expected = rows(generated), rows(reference)
        # Permit patch/editor build changes when the API itself is identical.
        changes = sorted(
            name
            for name in set(actual) | set(expected)
            if any(
                actual.get(name, {}).get(k) != expected.get(name, {}).get(k)
                for k in set(actual.get(name, {})) | set(expected.get(name, {}))
                if k != "editor"
            )
        )
        if changes:
            raise ValueError(f"Revisar cobertura ou API do editor em {changes}")


if __name__ == "__main__":
    main()
