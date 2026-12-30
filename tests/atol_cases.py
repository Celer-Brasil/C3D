"""Mesmos comandos no teste de paridade e na bancada da Guition S31."""

# (quadros de 20 ms, deslocamento X, deslocamento Y)
ROUTE = [(1, 0, 0), (48, 0, -100), (20, 0, 0), (267, 100, 0),
         (20, 0, 0), (280, 0, 100), (20, 0, 0)]


def grade():
    # Quatro planos visiveis, cada um com 25 x 25 quadrados de duas faces.
    # O quinto esta fora do alcance. As cinco instancias compartilham a malha.
    points = [[0, i/10, j/10] for i in range(26) for j in range(26)]
    indices = []
    for i in range(25):
        for j in range(25):
            k = 26*i + j
            indices.extend([k, k+1, k+26, k+1, k+27, k+26])
    surface = dict(points=points, indices=indices, glow=True, double=False, color=0xff0000)
    tiles = [dict(path="Tri", at=[0, y, z], center=[0, y+1.25, z+1.25], end=8, surfaces=[surface])
             for y, z in ((-2.5, -2.5), (-2.5, 0), (0, -2.5), (0, 0), (24, 0))]
    camera = dict(valid=True, path="Camera", current=True, eye=[-5, 0, 0], forward=[1, 0, 0],
                  fov=90, vertical=True)
    return dict(name="Grade", cameras=[camera], lights=[], objects=[], regions=tiles)


# Da terceira coleta ate os dois cristais do oeste e de volta ao porto.
RETURN = [(280, 0, -100), (20, 0, 0), (534, -100, 0), (20, 0, 0),
          (200, 0, -100), (20, 0, 0), (210, 0, 100), (20, 0, 0),
          (274, 100, 0), (20, 0, 0), (38, 0, 100), (20, 0, 0)]


def ram():
    """Cortar a proa do corsario do norte em velocidade."""
    return [[200, 300]] + [[226, 203]] * 100


def rescue():
    """Ficar a deriva sob fogo ate ser rebocado."""
    return [[200, 300]] + [[200, 200]] * 24 + [None] * 2300


def combat():
    """Sair do porto, receber o primeiro disparo, responder e esperar o naufragio."""
    return ([[200, 300]] + [[200, 200]] * 24 + [None] * 105 +
            ([[190, 530]] + [None] * 42) * 9 + [None] * 55)


def expedition(embark=True):
    """Toques curtos intercalados com arrastes no Farol. Um ponto por quadro."""
    trace = []

    def tap():
        trace.extend([[190, 530], None, None, None])

    def walk(dx, dz, count):
        trace.extend([[200, 300]] + [[200 + dx*100, 300 + dz*100]]*count + [None, None])

    tap()  # desembarcar
    walk(0, -1, 20)
    walk(-1, 0, 50)
    tap()  # lenha
    walk(1, 0, 100)
    tap()  # seixos
    walk(-1, 0, 50)
    walk(0, -1, 14)
    tap()  # machado
    tap()  # picareta
    walk(-1, 0, 50)
    walk(0, -1, 16)
    tap()  # madeira
    walk(0, 1, 16)
    walk(1, 0, 100)
    walk(0, -1, 16)
    tap()  # pedra
    walk(0, 1, 16)
    walk(-1, 0, 50)
    tap()  # motor
    if embark:
        walk(0, 1, 34)
        tap()
    return trace


def foundry():
    """Com o motor, atravesse o canal, desembarque na Pedreira e instale o pulso."""
    points = expedition()

    def sail(x, z, n):
        points.extend([[200, 300]] + [[200 + x*100, 300 + z*100]]*n + [None]*18)

    def walk(x, z, n):
        points.extend([[200, 300]] + [[200 + x*100, 300 + z*100]]*n + [None]*2)

    def tap():
        points.extend([[190, 530], None, None, None])

    sail(0, -1, 34)
    sail(1, 0, 190)
    sail(0, 1, 185)
    tap()
    walk(0, -1, 20)
    walk(-1, 0, 50)
    tap()
    walk(1, 0, 100)
    walk(0, -1, 30)
    tap()
    walk(0, 1, 16)
    walk(-1, 0, 50)
    tap()
    walk(0, 1, 34)
    tap()
    return points
