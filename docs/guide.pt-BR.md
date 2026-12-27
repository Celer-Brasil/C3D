# Celer 3D (Guition S31)

Biblioteca para jogos 3D em JS (ES5) na Guition S31. O motor é um blob CLRN de
23 KB (`engine.cpp`); `c3d.js` é a camada que o jogo usa. O primeiro jogo é o
[Salmoura](https://github.com/Celer-Brasil/CelerOS/wiki/Renderizacao-3D).

Há dois modos de cena:

- **Fundo assado:** o Blender renderiza cada câmera com cor e profundidade. O
  3D passa na frente e atrás dos móveis. Só são refeitos os blocos de 16 × 8
  pixels que algo tocou.
- **Câmera livre:** céu em degradê, luzes, névoa e malhas.

## Usar

```js
var C3D = require("c3d");
var g = C3D.open({ dir: System.appDir(), pack: "models", x: 160, y: 36, w: 704, h: 528 });
g.room("galpao");                 // cenário, luzes, colisão e câmeras
g.view(0);
var heroi = g.spawn("dalva", { x: 3, y: 2, yaw: 20, clip: "parada", shadow: 0.36 });
heroi.play("anda");               // transição automática entre clipes
var p = g.slide(x, y, 0.27);      // círculo contra os móveis
heroi.move(p.x, p.y, yaw);
g.view(g.viewAt(p.x, p.y));       // corte de câmera pela zona do piso
g.frame(dt);                      // desenha e apresenta
```

Metros, graus, milissegundos e cores `0xRRGGBB`. Z aponta para cima e `yaw` 0
olha para +X. O app precisa de `S.setNativeCanvas(true)` antes de abrir. O que
o JS desenha fora do retângulo 3D aparece na mesma troca de quadro.

| Chamada | Uso |
| --- | --- |
| `room(nome)`, `view(i)`, `viewAt(x, y)` | Cenário assado e câmera |
| `sky(topo, base)`, `camera(olho, alvo, focal)`, `fog(cor, m)` | Câmera livre |
| `ambient(cor)`, `light(i, {at, color, power})`, `fade(k)` | Até 6 luzes por vértice |
| `spawn(malha, {...})`, `clear()`, `only(obj)` | Até 24 objetos |
| `slide(x, y, r)`, `clearLine(x0, y0, x1, y1)`, `solids(lista)` | Colisão no piso, até 96 retângulos, mundo de ±32 m |
| `crop(h)` | Mostra só o topo do fundo e libera espaço para texto |
| `stats()` | Triângulos, blocos refeitos e ciclos |
| `obj.move`, `lift`, `tilt`, `play`, `done`, `attach(pai, osso)`, `tint`, `scale`, `shadow`, `screen`, `remove` | Objeto. O pai precisa de `slot` menor |

O [Orbit](../examples/orbit/main.js) é autônomo. O [exemplo com personagens](../exemplo/main.js) exige o pacote externo do Salmoura. Os nomes no trecho acima também pertencem ao jogo.

## Criar conteúdo

- `modelkit.py`: malhas por código, com partes rígidas por osso, cor por face e
  clipes escritos como funções do tempo. Limites: 24 ossos, 2048 vértices.
- `bake.py`: monta o cenário no Blender e exporta imagem, profundidade, móveis
  sólidos, luzes e zonas de câmera a partir da mesma descrição.
- `packroom.py`: 256 cores por câmera, profundidade por segunda diferença e LZ4.
  Três câmeras caem de 5,6 MB para cerca de 1 MB. Requer `liblz4` no PC.

`kb` em `open` é a PSRAM pedida em bloco único. O padrão, 3328 KB, cobre motor
(~2 MB), modelos e um cenário de ~1 MB. 6144 KB falhou por falta de um bloco
contíguo na placa de teste.

### Cenários com outras resoluções

O cabeçalho C3R1 determina as dimensões do fundo e da profundidade até
800 × 600. A projeção usa a largura real da câmera. Defina, por exemplo,
`RESOLUTION = (704, 528)` no módulo de cenários, passe a mesma tupla como
terceiro argumento de `pack_room` e use essas dimensões em `open`. O padrão
continua 800 × 600. Refazer o bake preserva o enquadramento completo.

Para reservar apenas o espaço necessário, defina `C3D_BG_WIDTH` e
`C3D_BG_HEIGHT` antes de incluir `engine.cpp` no jogo e no replay.
O Salmoura usa 704 × 528 e economiza 324.864
bytes nos buffers de cor e profundidade. A câmera livre mantém os limites
da tela. Ao mudar esses valores, recompile o blob e confira se a maior sala
cabe na memória solicitada por `open`.

### Importação offline de glTF 2.0

```py
from gltf import load_mesh
from modelkit import write_pack

ator = load_mesh("dalva.glb", max_tris=480)
# Registre os clipes em ator.clip(...) antes de empacotar.
indice = write_pack(caminho_bin, {"dalva": ator})
```

O importador lê GLB ou glTF com buffers locais ou embutidos em base64.
Exporte uma malha triangulada por arquivo em metros, frente +X, com
transformações aplicadas. Os dados glTF usam Y para cima. A conversão leva
as posições e os pivôs para Z acima, recalcula as normais e usa a cor base
linear do material. Emissão ativa o brilho e `doubleSided` ativa as duas faces.

Para uma armadura, use uma árvore de juntas nomeadas, matrizes inversas de
repouso e peso 1 no mesmo osso para os três vértices de cada face. Os eixos
de animação em repouso seguem os eixos do C3D. O importador não transfere
clipes, texturas, morph targets ou pesos mistos. O aparelho recebe só o pacote
binário. Veja [a criação de clipes](../examples/orbit/models.py) para associar clipes pelo
nome do osso.

## Medição

Medições anteriores ao Salmoura 0.2 na S31 a 320 MHz, `rgb_hz=46` (teto de 46,4 FPS), 2026-12-27. Uma passagem por caso.

| Cena | Triângulos visíveis | FPS |
| --- | ---: | ---: |
| Salmoura, uma personagem | ~760 | 46,4 (medido antes das últimas otimizações) |
| Salmoura, duas criaturas atacando | ~1 300 | 43,7 a 46,2 |
| Salmoura, três criaturas coladas | ~1 700 | 23 |
| Câmera livre, 640 × 480 | ~1 900 | 43,7 |
| Câmera livre, 800 × 600 | ~1 900 | 23,1 |

A troca é sincronizada: passar de uns 21 ms por quadro derruba de 46 para 23
FPS. Os primeiros segundos após entrar em um cômodo também são mais lentos.

O que rendeu: dividir cada malha em duas metades, uma por núcleo; bordas e
gradientes em ponto fixo; colisão no motor (a lógica JS caiu de ~15 para ~5 ms).
Não rendeu: faixas de 16 linhas e iluminar só vértices visíveis.

## Limites

Sem texturas, transparência ou sombra projetada entre objetos. As criaturas não
refletem no piso molhado, que é parte da imagem. O teste compara redesenho
parcial e completo no PC; os dois núcleos ao mesmo tempo só rodam na placa.
