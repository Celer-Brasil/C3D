# Celer 3D (Guition S31)

Biblioteca para jogos 3D em JS (ES5) na Guition S31. Atualize o módulo CLRN
(`c3d.bin`) e a API `c3d.js` juntos. O primeiro jogo é o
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
| `ambient(cor)`, `light(i, opções)`, `fade(k)` | Até 6 luzes pontuais, direcionais ou holofotes |
| `spawn(malha, {...})`, `clear()`, `only(obj)` | Até 24 objetos |
| `slide(x, y, r)`, `clearLine(x0, y0, x1, y1)`, `solids(lista)` | Colisão no piso, até 96 retângulos, mundo de ±32 m |
| `crop(h)` | Mostra só o topo do fundo e libera espaço para texto |
| `stats()` | Triângulos, blocos refeitos e ciclos |
| `obj.move`, `lift`, `tilt`, `play`, `done`, `attach(pai, osso)`, `tint`, `scale`, `shadow`, `screen`, `remove` | Objeto. O pai precisa de `slot` menor |

O [Orbit](../examples/orbit/main.js) é autônomo. O [exemplo com personagens](../exemplo/main.js) exige o pacote externo do Salmoura. Os nomes no trecho acima também pertencem ao jogo.

## Luzes, clipes e gestos

```js
g.light(0, {type: "directional", direction: [-1, 2, -2], color: 0xffe0b0, power: 1.2});
g.light(1, {type: "spot", at: [3, 2, 3], direction: [-1.5, -2, -2],
            inner: 10, outer: 24, color: 0xff9955, power: 14});
var farol = g.spawn("ice");
farol.play("spin", {mode: "pingpong", speed: 0.5}).seek(500);
var camera = require("orbit")(g, {target: [0, 0, 0.45], distance: 5.1, pitch: 19, focal: 0.9});
// Dentro do laço, uma leitura por quadro
var toqueCurto = camera.update(System.getTouches(), dt);
g.frame(dt);
```

- Use os índices de 0 a 5. Sem `type`, a luz é pontual. Passe `null` para apagar. A direção indica o sentido dos raios no mundo e a luz direcional mantém a intensidade à distância. No holofote, `inner` e `outer` medem os ângulos a partir do eixo. A intensidade cai suavemente entre eles. O ângulo externo aceita 1 a 90 graus e o interno aceita de zero até o externo. Os padrões são 21 e 30 graus. O cálculo por vértice pode perder feixes estreitos em faces grandes.
- `play` aceita `once`, `repeat`, `pingpong` e `default` (modo do pacote). Use `speed: 0` para pausar e `speed: 1` para retomar. `elapsed()` acompanha o tempo acumulado do clipe, inclusive a velocidade e o limite de 200 ms por quadro. `seek(ms)` posiciona a reprodução e `finish()` seleciona a pose final em modo único.
- Inclua [orbit.js](../orbit.js) para arrastar com um dedo e ampliar com dois. `update` devolve `true` ao soltar um toque curto. O Orbit usa esse gesto para sair. Ajuste `minDistance`, `maxDistance`, `minPitch` em graus e `autoRotate` em graus por segundo. O exemplo pede 512 KiB de PSRAM e usa [um módulo só para câmera livre](../examples/orbit/core.cpp). Para fundos assados, compile `engine.cpp` com as dimensões do cenário.

## Visibilidade e nível de detalhe

A câmera principal e a de reflexo testam separadamente a esfera de cada objeto antes de dividir a geometria entre os núcleos. Malhas com shader ficam fora desse teste porque seus vértices podem se deslocar. Gere os pacotes novamente com o `modelkit.py` atual para incluir o alcance das cadeias de ossos.

Defina `C3D_LOD` ao compilar o módulo e inclua a malha simplificada no pacote. No Orbit, `torre.lod("amberFar", 28, 3)` reduz o detalhe abaixo de 28 pixels internos por metro do modelo e restaura a malha original a partir de 31. A margem evita alternâncias perto do limite. A escala inclui a dos objetos pais. O limite aceita inteiros de 1 a 4095 e a margem de 0 a 127 (padrão 2). Use `torre.lod(null)` para desligar.

A malha alternativa precisa ter menos faces e manter nomes e índices dos ossos que usar. A animação continua na malha original. Uma malha definida com `reflectionMesh` tem prioridade no reflexo. Na câmera principal, `g.stats()` informa quantos objetos usaram a malha reduzida (`lodObjects`), quantas faces de entrada foram poupadas (`savedFaces`) e quantos objetos ficaram fora da câmera (`culled`).

O limite `C3D_MAX_VERTICES` vale por malha e tem padrão de 2048. O Orbit reserva 256 vértices por malha e usa `C3D_MAX_TRIANGLES=2048`. O módulo recusa pacotes que excedam o limite de vértices ao abrir.

## Halos em câmera fixa

Defina `C3D_HALOS` ao compilar o núcleo para um fundo com profundidade.
`ator.halo(0x603711, 17, 1.4)` coloca um brilho âmbar a 1,4 m acima da
raiz do ator, com raio de 17 pixels internos. A cor RGB soma luz à imagem.
O raio aceita inteiros de 0 a 96 e a altura opcional vai de -32 a 32 m.
Use `ator.halo(0, 0)` para apagar. A composição respeita a máscara de
visibilidade, o corte da câmera e os obstáculos à frente da fonte.
A tolerância de 32 cm permite que a própria superfície do emissor fique
iluminada. O efeito usa o mapa de blocos dos dois buffers para limpar o
rastro ao mudar de posição ou remover o objeto.

A altura do halo é relativa ao osso raiz. Em um personagem com a raiz no quadril, desconte a altura do quadril.

## Lanterna em câmera fixa

`C3D_LANTERN` ilumina o fundo em tempo real a partir de um osso, com sombra dos sólidos da sala. Requer cenário com paleta e profundidade. A luz usa uma grade de 8 × 8 pixels e 32 níveis de paleta.

```js
g.torch(hero, { bone: "cabeca", power: 1, inner: 13, outer: 31, reach: 11,
                ahead: 0.16, up: 0.14, pitch: -15, glow: 0.27, radius: 1.3 });
g.torchFlash(0.8);     // clarão curto, 0 desliga
g.night(0.85, 0.625);  // penumbra e energia das luminárias; null usa a paleta crua
```

- `g.torch(null)` desliga a lanterna. Os ângulos são em graus e as distâncias em metros.
- Só os blocos com luz alterada são refeitos. Mudar `g.night` redesenha a tela inteira. Repetir o mesmo valor não custa nada.
- Metade da grade é avaliada por quadro enquanto só a pose muda. `C3D_LANTERN_WAIT` (12) e `C3D_LANTERN_STEP` (36) definem a espera e o menor degrau aplicado na hora. Com `ms` igual a zero a fila para.
- Num giro brusco, o facho avança a cada `C3D_LANTERN_SWEEP` (3) quadros, sem repintar toda a varredura em cada um. Ele alcança a pose assim que o giro desacelera.
- `C3D_PIPELINE` devolve o controle ao app durante a troca de buffer em alvos SWP1. Exige firmware com `CONFIG_CELEROS_NATIVE_JOBS`. Nos demais, a espera permanece em `nativeScreen`.

## Shaders nativos

Defina `C3D_SHADERS` antes de incluir `engine.cpp` ou `host.h`. O CelerOS executa os dois estágios na CPU. O JavaScript escolhe o programa e envia parâmetros. O módulo nativo contém o código C++ compilado. O [Orbit](../examples/orbit/core.cpp) também ativa `C3D_SKY_HORIZON` para que o degradê termine no horizonte da câmera livre.

### Água

Use uma [grade horizontal subdividida](../examples/orbit/models.py) com Z para cima. Concentre vértices onde as ondas encontram outros objetos. No Orbit, a grade alcança 63 m em cada direção no desktop e 8 m no pacote compacto da S31. A altura das ondas continua em metros no mundo.

```js
var mar = g.spawn("sea", {z: 0.075, scale: 4}).shader("water", {
    color: 0x041d49, accent: 0x039db2, speed: 1,
    height: 0.055, frequency: 1, foam: 1, detail: 1
});
mar.uniform("height", 0.08);
mar.uniform("detail", 0);
```

O exemplo mostra os valores iniciais. `color` e `accent` são cores RGB de 24 bits para água profunda e cristas. `height` vai de 0 a 1 m, `frequency` de 0,05 a 8 e `foam` de 0 a 2. A espuma aproxima o contato com objetos próximos pelo raio de `shadow`. O primeiro sol ativo acima do plano produz brilho especular. A água é opaca e aproxima a reflexão do céu.

Com `detail: 0`, o motor dispensa duas leituras por pixel e mantém as ondas geométricas. Use 1 para restaurar as ondulações finas. `uniform` conserva o tempo do programa. `speed` vai de 0 a 16 e zero pausa o efeito. Chamar `shader` de novo reinicia tempo e parâmetros. `shader(null)` restaura o material original. `g.stats().shaded` conta triângulos com shader após o recorte. Um programa ausente no módulo gera uma exceção em JS.

### Reflexos e ondas por toque

No [Orbit](../examples/orbit/main.js), mantenha o dedo parado por 350 ms para criar uma onda. Arraste para girar, use a pinça para aproximar e dê um toque curto para sair. O controle chama `onHold(x, y)` uma vez por pressão. Um segundo dedo ou um deslocamento acima de oito pixels cancela a espera.

```js
mar.reflection(0.65);
function tocar(x, y) {
    var ponto = g.plane(x, y, mar.z);
    if (ponto) mar.ripple(ponto.x, ponto.y, 0.11);
}
```

- Após o primeiro quadro, `g.plane(x,y,z)` projeta um pixel da tela no plano horizontal de altura `z` em metros. Considera a origem do último alvo, recorte e escala 2×. Use antes de mover a câmera. Devolve `{x,y}` com resolução de 1/512 m ou `null` fora do alvo, atrás do plano próximo, com raio paralelo ou fora do alcance de ±32 m. O teste usa um plano infinito e ignora oclusão e limites da malha.
- `ripple(x,y,altura)` recebe posições mundiais de −32 até menos de 32 m, com passo de 1/64 m. A altura vai de 0,001 a 0,255 m e vale 0,08 m por padrão. Até quatro pulsos compartilham a cena. Um novo pulso substitui o de maior idade quando a lista está cheia. Cada onda altera a altura e a normal durante dois segundos do relógio do shader. Uma grade mais densa mostra melhor o efeito.
- Para espelhar objetos, compile com `C3D_SHADERS` e `C3D_REFLECTIONS`. `reflection(k)` aceita de 0 a 1 em 32 intervalos. Zero desliga o reflexo desse objeto. A última superfície ativada recebe o único espelho da cena, na altura da raiz da malha horizontal. Trocar o shader ou remover o objeto limpa o reflexo e as ondas.
- A câmera livre reflete as malhas de material comum acima da água, com textura e iluminação. O recorte exclui partes submersas. O espelho não inclui sombras de piso, objetos com shader, fundos assados ou objetos ocultos por `g.only`. Use `g.only([modelo, agua])` para isolar uma miniatura com reflexo e `g.only(null)` para restaurar a cena. A vista auxiliar usa um quarto de cada dimensão e reaproveita a pose, os lotes e a profundidade por faixa. `g.stats()` separa os triângulos (`reflected`), descartes (`reflectionDrops`) e ciclos (`reflectionCycles`) dessa vista. Esses ciclos já entram em geometria e no total.

### Programa do app

```cpp
#define C3D_SHADERS
#define C3D_SHADER_FILE "examples/shaders/bands.inc"
#include "engine.cpp"
```

Compile o módulo com o [exemplo de faixas](../examples/shaders/bands.inc) e use `farol.shader(16, {u0: 0.03, u1: 4, color: 0x203954, accent: 0xffbb42})`. O caminho do arquivo parte de `engine.cpp`. O código entra no namespace `c3d`.

- `appShader(id)` aceita os programas disponíveis entre 16 e 255. Cada objeto tem `color`, `accent`, `speed` e `u0` a `u3` de −8192 a 8192, acessíveis em `p.u[0..3]`. Os escalares têm precisão de milésimos. `p.time` avança em segundos, com retorno a zero a cada 32 s e passo de quadro limitado a 200 ms antes de aplicar a velocidade.
- `appVertex(s,p,world,normal)` recebe a posição após a pose e a normal unitária no mundo. Pode deslocar `world` antes da projeção. Devolve três valores em `Vec`, limitados a ±8192. O recorte preserva o sinal e a interpolação é linear na tela.
- `appFragment(s,p,x,y,attr)` recebe os valores interpolados após o teste de profundidade. Devolve RGB565 em ordem nativa. O programa substitui o material, incluindo textura, iluminação e névoa. Aplique `s.fade` ao gerar a cor. Os dois núcleos podem chamar o programa simultaneamente. Evite alocações e estado mutável compartilhado.

Com `C3D_WATER_PERSPECTIVE`, a água detalhada projeta as coordenadas das ondas no plano horizontal médio do mar e reutiliza a perspectiva por linha. A profundidade e a iluminação acompanham a superfície deslocada. Se a projeção falhar ou a câmera girar no eixo de visão, o shader usa as coordenadas interpoladas do triângulo.

O recurso reserva 4 KiB para ondulações, 12 KiB para paletas e cerca de 1 KiB para parâmetros e contadores. Os reflexos acrescentam um buffer RGB565 de 75 KiB, contadores e máscaras de cobertura. O Orbit para S31 usa 406.144 bytes de arena e 29.968 de modelos, dentro de 512 KiB. Sem `C3D_SHADERS`, essas reservas extras desaparecem.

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

ator = load_mesh("dalva.glb", max_tris=480, animation_fps=15)
indice = write_pack(caminho_bin, {"dalva": ator})
```

O importador lê GLB ou glTF com buffers locais ou embutidos em base64.
Exporte uma malha triangulada por arquivo em metros, frente +X, com
transformações aplicadas. Os dados glTF usam Y para cima. A conversão leva
as posições e os pivôs para Z acima, recalcula as normais e usa a cor base
linear do material. Emissão ativa o brilho e `doubleSided` ativa as duas faces.

Para uma armadura, use uma árvore de juntas nomeadas, matrizes inversas de
repouso e peso 1 no mesmo osso para os três vértices de cada face.
Sem `animation_fps`, o importador ignora as animações e você pode [criar clipes por código](../examples/orbit/models.py).
Com 1 a 120 amostras por segundo, ele converte trilhas `LINEAR` e `CUBICSPLINE` de rotação das juntas
e translação da raiz. Para malhas sem armadura, anime o próprio nó da malha.
O importador calcula as [curvas cúbicas do glTF](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#interpolation-cubic) no PC.
Ele multiplica as tangentes pelo intervalo em segundos e normaliza as rotações amostradas.
Um clipe pode misturar trilhas lineares e cúbicas. O modo `STEP` fica fora desse fluxo.
A placa interpola ângulos
e deslocamentos quantizados. Clipes importados tocam uma vez por padrão.
Cada clipe ocupa 16 bytes mais `6 × (ossos + 1)` bytes por amostra, com
alinhamento final de 4 bytes. O limite é de 256 clipes por malha.
Escala animada, morph targets e pesos mistos ficam fora desse formato.

### Texturas RGB565

Defina `C3D_TEXTURE_TRIS` antes de incluir `engine.cpp` ou `host.h`, como no [Orbit](../examples/orbit/core.cpp). O valor deve ser par e não pode ultrapassar `C3D_MAX_TRIANGLES`. Com 256, cada núcleo reserva espaço para 128 triângulos após o recorte. Cada entrada usa 40 bytes na S31, totalizando 10 KiB. Sem essa opção, o motor usa a cor base e dispensa a reserva.

```python
from pathlib import Path
from gltf import load_mesh
from modelkit import write_pack

farol = load_mesh("farol.glb", texture_size=128, mipmaps=3)
malhas = write_pack(Path("models.bin"), {"farol": farol})
```

- O importador lê `baseColorTexture` de materiais opacos, em PNG ou JPEG, dentro do GLB, em arquivos locais ou em dados base64. Escolha de 1 a 512 pixels para o maior lado. A conversão preserva a proporção e ignora as texturas se você omitir `texture_size`. Cada eixo aceita `REPEAT` e `CLAMP_TO_EDGE`. Espelhamento, transformação de textura e transparência ficam fora desse fluxo.
- Em malhas por código, passe `uv=coords, texture=texture565(imagem)` a `Mesh.add`. Use um par UV por vértice de entrada, com origem no canto superior esquerdo. Duplique os vértices nas costuras. As coordenadas vão de −16 a 15,9995 em passos de 1/2048. O motor multiplica a cor iluminada da face pela textura antes de aplicar a névoa. A amostragem usa o texel mais próximo e corrige a perspectiva a cada oito pixels ou a cada pixel quando a profundidade varia rapidamente.
- Defina `mipmaps` em `load_mesh` ou `texture565` para gerar de 0 a 9 níveis extras (padrão 0). O conversor reduz cada dimensão pela metade até 1 e calcula a média das cores antes de converter para RGB565. Cada nível extra ocupa 8 bytes mais dois por texel, com alinhamento de quatro bytes. A imagem original vem primeiro, então módulos sem mipmaps continuam lendo a textura base.
- Defina `C3D_MIPMAPS` junto com `C3D_TEXTURE_TRIS` para ativar o filtro. Cada triângulo recortado escolhe um nível pelos gradientes UV corrigidos pela perspectiva no centro da face. O motor reduz o nível enquanto houver pelo menos dois texels por pixel interno. Isso reduz a cintilação à distância, mas suaviza os detalhes finos. `g.mipmaps(false)` restaura a imagem base. Passe `true` para reativar. A chamada devolve falso quando o recurso está indisponível. `g.stats().mipmapped` conta os triângulos da câmera principal que usaram níveis menores.
- Pacotes sem textura continuam em C3M1. O C3M2 acrescenta quatro bytes por vértice de cada malha texturizada. Até 31 texturas distintas compartilham uma tabela por pacote. Reserve 12 bytes por imagem mais dois por texel e alinhamento de quatro bytes. O Orbit usa uma única imagem de 64 × 64 nos quatro faróis. O pacote compacto ocupa 29.968 bytes e o app pede 512 KiB de memória de trabalho.
- `g.textures(false)` exibe a cor base. Passe `true` para restaurar as texturas. O retorno é falso quando o módulo não tem esse recurso. Consulte `g.stats().textured` para saber quantos triângulos receberam textura. `textureFallback` conta os que excederam a reserva e mantiveram a cor base. Eles continuam visíveis e não entram em `dropped`.

Rode `build/desktop/c3d_orbit build/desktop/orbit --bench` após compilar em Release. Em um i7-12650H a 800 × 600, as medianas de três execuções foram 0,431 ms por quadro sem texturas e 0,644 ms com texturas. Ao adicionar o mar aos faróis texturizados, o quadro passou a 1,649 ms com `detail: 0`, 2,146 ms com `detail: 1` e 2,575 ms com detalhe e reflexos. Cada passagem teve 30 quadros de aquecimento e 600 cronometrados. A medição exclui a apresentação no painel.

## Medição

### Orbit 0.9.0 com mipmaps

No aplicativo instalado, com a câmera a 6° e 5,1 m, o painel da S31 registrou **2.994 quadros em 64,662 segundos (46,30 FPS)** em 3.000 sincronizações, sem timeouts nem falta de dados. O app informou escala 4× durante toda a medição.

Os quatro faróis compartilham uma textura de parede de 64 × 64 e três níveis menores (32 × 32, 16 × 16 e 8 × 8). Eles acrescentam 2.712 bytes ao pacote de modelos. O módulo da S31 cresceu 792 bytes. A arena continua ocupando 406.144 bytes. A imagem fica mais suave à distância. No teste quadriculado no computador, deslocar o painel em meio pixel alterou os 576 pixels da amostra sem filtro e nenhum com filtro.

Na Guition S31 a 320 MHz, cada vista passou por dois testes com a ordem do filtro invertida. Cada caso usou 12 quadros de aquecimento e mediu uma volta completa em 108 quadros com escala fixa e 25 ms de animação simulada por quadro. O FPS inclui a apresentação. O tempo do núcleo exclui essa etapa.

| Vista em 1024 × 600 | Escala | Núcleo sem mipmaps | Núcleo com mipmaps | FPS com mipmaps |
| --- | --- | --- | --- | --- |
| 6°, 5,1 m | 4× | 15,63–16,36 ms | 15,51–15,53 ms | 46,39 |
| 45°, 5,1 m | 8× | 17,06–17,07 ms | 16,94–17,00 ms | 46,39 |
| 6°, 3 m | 6× | 16,37–16,39 ms | 16,28–16,32 ms | 46,39 |
| 6°, 9 m | 4× | 14,06 ms | 13,97–14,08 ms | 45,55–46,39 |

### Orbit 0.8.0 em tela cheia

O Orbit instalado apresentou **2.994 quadros em 64,661 segundos (46,30 FPS)** na posição padrão de 6° e 5,1 m. O painel RGB registrou 3.000 sincronizações sem timeouts nem falta de dados. O app informou escala 4× durante toda a medição.

Na Guition S31 a 320 MHz, a mesma cena de 1024 × 600 rodou duas vezes em órbita automática a 28°/s. Uma execução usou resolução adaptativa e a outra manteve a escala 4×. Em cada posição, o teste aqueceu por 24 quadros e mediu os 120 seguintes, incluindo a apresentação. Consultou as estatísticas uma vez por posição. As duas passagens por 45° deram o mesmo resultado.

| Inclinação | Distância | Fixa 4× | Adaptativa | Escala usada |
| --- | --- | --- | --- | --- |
| 6° | 5,1 m | 46,39 FPS | 46,01 FPS | 4× |
| 19° | 5,1 m | 46,40 FPS | 46,39 FPS | 4× |
| 45° | 5,1 m | 23,20 FPS | 46,01 FPS | 8× |
| 85° | 5,1 m | 23,20 FPS | 23,20 FPS | 8× |
| 6° | 3 m | 45,63 FPS | 46,39 FPS | 6× |

A escala adaptativa voltou a 4× na posição inicial. Em 8×, a engine desenha 128 × 75 pixels e os contornos ficam mais serrilhados. A 85°, essa perda de detalhe não trouxe ganho de FPS. Para preservar mais detalhes, limite `maxScale` a 6 ou desligue a adaptação para manter a resolução inicial.

### Orbit 0.7.0 em tela cheia

Na Guition S31 a 320 MHz, o Orbit instalado no SD apresentou **2.995 quadros em 64,661 s (46,32 FPS)** em 3.000 sincronizações do painel, sem timeouts nem falta de dados. A órbita automática usa 28°/s, inclinação de 6° e distância de 5,1 m. O alvo interno de 256 × 150 é ampliado 4× para 1024 × 600. A reserva caiu de 1.024 para 512 KiB. O mar passou de 288 para 200 triângulos e cada farol distante usa 99 faces em vez de 154.

Nos testes curtos descritos abaixo, com LOD e sem impulsos, o app marcou 45,63 FPS a 6°, 44,88 a 19° e 23,19 a 45°. A 6° e 9 m, o LOD poupou 220 faces por quadro e reduziu o tempo médio do núcleo de 14,59 para 13,87 ms. A 19° e 5,1 m, o tempo caiu de 17,53 para 17,19 ms, mas a taxa passou de 46,37 para 44,88 FPS. A apresentação sincronizada e a variação entre quadros afetam os testes curtos. Nenhuma das 12 séries excedeu as reservas de geometria, reflexos ou texturas.

### Orbit 0.6.0 em tela cheia

Na Guition S31 a 320 MHz, o app instalado no cartão SD apresentou **2.995 quadros em 64,662 s (46,32 FPS)** em órbita automática a 28°/s, inclinação de 6° e distância de 5,1 m. O contador RGB do painel registrou 3.000 sincronizações, sem timeout ou falta de dados. O app mantém a tela acesa durante a execução. Para repetir, execute `bash platforms/celeros/build.sh /caminho/do/CelerOS`, instale `build/Orbit` e compare as diferenças entre `trocas` e o tempo em ms em duas linhas `RGB vsync` do log. O app também informa o FPS a cada quatro segundos.

A saída de 1024 × 600 usa renderização interna de 256 × 150. O pacote compacto reduz a malha do mar e usa 32 triângulos por farol no espelho. Em testes separados com oito quadros de aquecimento e 60 ângulos espaçados por 6°, o painel entregou 46,37 FPS com quatro impulsos na água a 6°, 41,55 FPS a 19° sem impulsos e 23,19 FPS a 45° sem impulsos. O teste consulta estatísticas por quadro. Mais água visível ou zoom próximo podem custar uma sincronização. A versão anterior, com outra câmera, malhas completas e reflexos em 800 × 600, atingiu 7,82 FPS nesse teste sem impulsos.

### Medições anteriores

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

Sem transparência ou sombra projetada entre objetos. As criaturas não
refletem no piso molhado, que é parte da imagem. O teste compara redesenho
parcial e completo no PC; os dois núcleos ao mesmo tempo só rodam na placa.

## Aceleração na Guition S31

Defina as opções antes de incluir `engine.cpp`. Por padrão, o motor usa faixas de oito linhas e dispensa reservas extras para cores e ampliação.

- `C3D_LIGHT_CACHE_VERTS` reserva 12 bytes por vértice. Depois de posicionar os objetos e ajustar as luzes, `g.cacheLighting()` devolve o número de objetos em cache. Funciona com um osso rígido, material uniforme nas faces, sem pai, clipe ativo ou névoa de distância. Aceita cores por vértice. A câmera pode girar. Mudanças no objeto, nas luzes ou no fade invalidam as entradas afetadas. Chame novamente ou mantenha a iluminação dinâmica. Para usar uma área própria, passe memória persistente alinhada em quatro bytes a `c3d::cacheLighting(state, slot, data, bytes)`. O retorno é o número de bytes usados.
- `C3D_PIXEL_SCALE` habilita `pixelScale` em `open` ou na área de `frame` para câmera livre. Use 1, 2, 4, 6 ou 8. A altura deve dividir exatamente. Em 1×, 2×, 4× e 8×, a largura interna precisa ser múltipla de 16. Em 6×, a largura de saída precisa ser múltipla de 16. Para 1024 × 600, o motor usa 176 × 100 internamente e recorta 16 pixels de saída de cada lado para preservar o campo de visão. `plane` e `screen` usam coordenadas físicas da última área apresentada com sucesso. Use separadamente de `scale2`.
- Chame `g.adaptiveScale({maxScale: 8, budgetMs: 18, recoverMs: 15.5, mhz: 320})` depois de definir `g.pixelScale = 4`. O controle usa as escalas compatíveis entre a inicial e `maxScale`. Mede os ciclos nativos antes da apresentação com a frequência informada (padrão de 320 MHz). Cada quadro acima do orçamento soma um ponto para reduzir a resolução. Cada quadro abaixo do limite de recuperação soma um ponto para aumentá-la. As demais amostras subtraem dois da respectiva pontuação até o mínimo de zero. Os limites são 4 e 20 pontos. O controle ignora os dois primeiros quadros ao iniciar e após cada troca. Áreas explícitas em `frame` ficam fora da adaptação. Leia `g.renderScale` ou `g.stats().renderScale` para saber a escala do último quadro bem-sucedido. Use `g.adaptiveScale(null)` para voltar à escala fixa.
- Com `C3D_REFLECTIONS`, `obj.reflectionMesh("amberLow")` substitui a geometria só na captura do espelho. Use os mesmos índices de ossos da malha principal ou só a raiz. Passe `null` para restaurar a malha original.
- Com `C3D_SHADERS`, `C3D_WATER_RANGE` limita a água horizontal em câmera livre à profundidade da origem da malha mais o valor em metros. As primeiras oito linhas internas fazem a transição para a névoa. No Orbit o valor é 2,15 m. `C3D_NO_FLOOR_SHADOWS` desliga as elipses do piso e preserva os raios usados para a espuma.
- `C3D_STRIP_HEIGHT=4` permite que as duas faixas usem 33.280 bytes da SRAM (33.440 com `C3D_WATER_PERSPECTIVE`) via VID1. Se faltar espaço, ficam na PSRAM. Faixas menores consomem mais referências de triângulos. Acompanhe `g.stats().dropped`.
- XespV empacota 16 pixels por vez no núcleo 1 depois de verificar a ordem dos bytes. O outro núcleo e os alvos desalinhados usam código escalar. Para comparar, defina `C3D_NO_SIMD`.
- `C3D_SCALE_OFFSET` indica o início de uma área exclusiva na memória do módulo, alinhada em 64 bytes, depois do motor, dos modelos e dos cenários. Inclua essa área no valor de `kb`. Para 1024 × 600, reserve 307.200 bytes para 512 × 300. Arredonde o passo reduzido para o próximo múltiplo de 32 pixels. Passe `scale2: true` na área de `g.frame(dt, area)` com câmera livre, largura múltipla de 32 e altura par. Sem suporte ou espaço, a resolução continua nativa. Se o PPA recusar a transferência, a CPU duplica os pixels do quadro.
- `g.stats()` expõe `sram`, `simd` e `scale2` nos bits 16, 32 e 64 do retorno nativo. A pintura inclui ampliação e conversão da saída.

O [ensaio com quatro GLBs](guide.md#glb-viewer-benchmark) mediu os ganhos por etapa. A projeção passou de 32 para 16 bytes por vértice. A iluminação dinâmica fica em um vetor separado. A ampliação bilinear do PPA ainda exige conversão dos bytes RGB565 na saída e custou mais tempo que a resolução nativa nos quatro modelos.

## Renderização ordenada para voo

O [Venturi](https://github.com/Celer-Brasil/CelerOS-OpenApps/tree/main/projects/Venturi) usa o [renderizador ordenado](../ordered.h) do C3D. É indicado para cenas opacas com ordem de profundidade conhecida. O caminho compartilha vetores, matrizes e a interface de vídeo com o restante da biblioteca. Para objetos que se cruzam, use o z-buffer de `engine.cpp`.

Mantenha uma instância de `c3d::ordered::Renderer<Width, Height>` por alvo. Reserve pelo menos `Renderer<Width, Height>::bytes` bytes de memória persistente alinhada, incluindo CIO1 no início. A largura deve ser múltipla de 32 e o máximo é 1024 × 600. Chame `renderer.render(scratch, screen, scene, profile, clearY, clearColor)` por quadro. O retorno informa triângulos enviados, ciclos, aceleradores e estouro das listas.

A cena expõe `bool ppa` e implementa `void paint(Geometry& g, bool front) const`. As duas chamadas podem ocorrer simultaneamente. Em cada lista, chame `g.begin(w,h)`, envie as faces do fundo para a frente e chame `g.finish()`. Cubra a tela com cores RGB565 diferentes de zero. Zero indica pixel intocado. Quando `ppa` for verdadeiro, a área a partir de `clearY` já foi preenchida. Mantenha os vértices diante da câmera e as coordenadas projetadas entre −16.000 e 16.000 pixels. A câmera olha para +Y com +Z para cima. `mesh` projeta faces indexadas e `ribbon` compartilha as arestas entre pares de triângulos.

Use `g.ribbon(y0,y1,row)` para vetores temporários e `g.ribbonRef(y0,y1,row,dx)` para faixas rígidas como as nuvens do Venturi. A segunda função desloca a geometria na horizontal sem copiá-la. Mantenha o vetor válido e imutável até as duas tarefas terminarem e `render()` retornar. Cada `Geometry::Column` contém as coordenadas X superior e inferior e duas cores RGB565 para as faces. Ordene as duas bordas por X crescente. Inclua uma coluna final para fechar a faixa. O motor ignora as cores dessa coluna.

Se a mesma faixa aparece em vários quadros, use `Geometry::PreparedRibbon<N>` com a coluna final incluída em `N`. Preencha `strip.row`, chame `strip.prepare()` após cada alteração da geometria e envie `g.ribbonRef(y0,y1,strip,dx)`. O motor reutiliza a contagem das faces de área positiva enquanto a faixa couber na largura da tela. Quando há recorte horizontal, ele reconta as faces. A rasterização e o teste de cobertura continuam a cada quadro.

Nas cenas ordenadas, [core/water.h](../core/water.h) expõe os mesmos cálculos de ondas, Fresnel e Blinn usados pelo shader Water. `water::displace` modifica a posição recebida e devolve a normal e a altura normalizada da onda. Passe vetores unitários a `water::reflected` e `water::specular`. O vetor de visão aponta para o observador e a direção da luz acompanha os raios. O Venturi calcula a iluminação dos painéis distantes quando a resolução muda e amostra as cristas em movimento durante o voo.
