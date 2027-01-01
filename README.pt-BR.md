<h1 align="center">
  <a href="docs/brand/"><img src="docs/brand/c3d-logo.svg" alt="C3D · Celer 3D Engine" width="500"></a>
</h1>

[English](README.md) · **Português (Brasil)** · [Guia da engine](docs/guide.pt-BR.md) · [Próximos passos](ROADMAP.md)

**Crie cenas 3D no Godot 4 e execute-as no ESP32-S31.** Com o [plugin da C3D](examples/godot/README.md#experimentar-no-linux), você confere a prévia no editor e exporta um app do [CelerOS](https://github.com/Celer-Brasil/CelerOS) para a Loja ou o microSD. O plugin compila um subconjunto de GDScript para código nativo RISC-V. Na placa, a C3D usa o [perfil experimental CLRN](#compilar-para-o-celeros) e dispensa o Godot.

![Godot 4.8 com a prévia da C3D para a cena Docas, com o farol, a gaivota e as cargas no trapiche](docs/images/godot-docas.png)

*Prévia de [Docas](examples/godot/docas.tscn) renderizada pela C3D no Linux. Na Guition S31, a cena registrou média de [46,40 FPS](examples/godot/README.md#custo-na-guition-s31) com o fundo em cache, o piloto parado e a gaivota e os respingos em movimento.*

**[Experimente o projeto no Godot](examples/godot/README.md#experimentar-no-linux)** · [Exporte para a S31](#editar-uma-cena-no-godot) · [Compile a C3D no Linux](#renderize-a-primeira-cena)

## Mais exemplos no ESP32-S31

A C3D renderiza pela CPU em C++17. Na S31, cada jogo exportado usa uma entrada nativa APP1. A lógica compilada e a árvore de nós rodam sem Duktape. No Linux, a engine gera quadros em memória.

| Salmoura · câmera fixa | Visor 3D · modelo GLB |
| --- | --- |
| ![Dalva atrás do gerador na sala de máquinas](docs/images/s31-salmoura.png) | ![Águia com os contadores de quadros e triângulos](docs/images/s31-aguia.png) |

As duas capturas são da Guition S31. Salmoura desenha os personagens sobre uma imagem pré-renderizada com mapa de profundidade. O Visor 3D usa câmera livre e um importador GLB próprio. [Veja a caravela em tela cheia](docs/images/s31-caravela.png).

No [Venturi](https://github.com/Celer-Brasil/CelerOS-OpenApps/tree/main/projects/Venturi), a rota de voo determina a ordem do cenário. O [renderizador ordenado](ordered.h) aproveita essa ordem para desenhar o vale sem um buffer de profundidade. Compare com a cena [Orbit](examples/orbit), em que você pode girar a câmera livremente e tocar na água para criar ondas nos reflexos.

## Renderize a primeira cena

No Linux, instale um compilador C++17, CMake 3.20+, Python 3.10+ com venv, Node.js 18+ e a biblioteca LZ4 (`liblz4-1` no Ubuntu). Na raiz do repositório, execute os comandos abaixo.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cmake -S . -B build/desktop -DPython3_EXECUTABLE="$(command -v python)" -DCMAKE_BUILD_TYPE=Release
cmake --build build/desktop --parallel
ctest --test-dir build/desktop --output-on-failure
```

Abra **`build/desktop/livre.ppm`** para ver o primeiro quadro. O teste Orbit gera duas malhas articuladas e uma superfície de água no computador e compara o redesenho parcial com o completo durante 400 quadros. Para repetir, execute `build/desktop/c3d_orbit build/desktop/orbit`. O exemplo funciona sem placa e sem os arquivos dos jogos.

<img src="docs/images/orbit.png" width="480" alt="Orbit com quatro faróis âmbar e turquesa renderizados no Linux">

## Recursos disponíveis

- **Rasterização** com buffer de profundidade, recorte no plano próximo, cor RGB565, atualização em blocos de 16 × 8 e uso opcional dos dois núcleos.
- **Visibilidade** com descarte de objetos fora da câmera e [nível de detalhe por objeto](docs/guide.pt-BR.md#visibilidade-e-nível-de-detalhe).
- **[Shaders nativos](docs/guide.pt-BR.md#shaders-nativos)** de vértice e fragmento com parâmetros por objeto, água animada, reflexos planares, ondas por toque e espuma de contato.
- **[Texturas RGB565](docs/guide.pt-BR.md#texturas-rgb565)** com conversão de PNG e JPEG no PC, mipmaps opcionais, correção de perspectiva e limite configurável de triângulos na S31.
- **Iluminação** com luz ambiente, até seis luzes pontuais, direcionais ou holofotes por cena, névoa e sombras no chão.
- **Animação** com ossos rígidos, clipes glTF `LINEAR` e `CUBICSPLINE`, transições, reprodução de ida e volta e objetos presos aos ossos.
- **Toque** com órbita por arraste, zoom por pinça e ondas ao manter o dedo sobre a água no [Orbit nativo](examples/orbit/main.cpp).
- **Ferramentas** para importar um subconjunto de glTF 2.0, gerar malhas, preparar ambientes no Blender e compactar cor e profundidade com LZ4.

O Orbit 0.9.0 sustentou **46,30 FPS** na Guition S31 com mipmaps e resolução adaptativa. A vista padrão usa 256 × 150 internamente e ocupa o painel de 1024 × 600. A engine e os modelos compartilham 512 KiB de PSRAM. [Medições e limites](docs/guide.pt-BR.md#medição).

## Editar uma cena no Godot

Use `.venv/bin/python platforms/godot/export.py caminho/do/jogo --all build/jogo` para Linux, Windows, Android de teste e CelerOS. Consulte a [compatibilidade e os testes com dois jogos abertos na S31](docs/godot-projects.md). Para o [destino APP1](docs/godot-native-app.md), o GDNC e a C3D compilam scripts e árvore em C++ para jogos compatíveis com o perfil 2D ou 3D com Bullet. Veja [PinPal Bowling](docs/godot-bowling.md) e [Cubio na S31](docs/godot-cubio.md).

Veja [temas e controles nativos](docs/godot-ui.md) e [RigidBody Character 3D com instâncias dinâmicas](docs/godot-rigidbody.md).

A S31 entra nesse fluxo como qualquer destino, com otimizações que a exportação decide sozinha. Consulte as [vinte melhorias de compatibilidade](docs/godot-compat.md): diagnóstico com `--doctor`, `--devices` e `--report`, resolução adaptativa, InputMap como barramento de entrada da S31, Panel, ProgressBar e quadros de Sprite2D no perfil 2D, efeitos de áudio curtos e XespV também na ampliação 4×.

A árvore nativa aceita projetos 2D e usa Bullet em cenas 3D. Se uma cena exigir Box2D, a exportação para a S31 sinaliza a incompatibilidade. Confira a [cobertura da API](docs/godot-native-app.md).

[Simplifique um esqueleto da Quaternius e converta animações para a C3D](docs/rigging.md) no editor do Godot ou pela linha de comando.

Experimente [Atol](examples/atol/README.md), um jogo de mundo aberto com navegação, exploração a pé, fabricação, patrulhas A*, combate naval, ciclo de dia e noite, sombras dinâmicas, reflexos na água, raios e orçamento de 10.000 triângulos por quadro. Execute `.venv/bin/python platforms/godot/export.py examples/atol --preview` para converter uma cópia temporária do projeto. Use `--check` para verificar compatibilidade ou `--zip build/godot/Atol.zip` para compilar para a S31. Importe somente projetos confiáveis.

Os seis jogos que serviram de teste à engine viraram [jogos completos para a S31](docs/godot-examples.md), com controle de toque, 1024 × 600 e as medições na placa: [Maré Alta](examples/games/mare-alta/README.md), [Pong](examples/games/pong/README.md), [Snake Godot](examples/games/snake/README.md), [Campo Minado Godot](examples/games/campo-minado/README.md), [Archipel](examples/games/archipel/README.md) e [PinPal Bowling](examples/games/pinpal/README.md): os seis estão na Loja do CelerOS como pacotes APP1 nativos (`main.clrn`, GDScript compilado pelo GDNC) e também instalam pelo microSD.

No Godot 4.8, use **Projeto → Exportar → CelerOS S31** para gerar o ZIP
completo para microSD. Os [exemplos](examples/godot/README.md) incluem
três presets com cenas iniciais diferentes. [Docas](examples/godot/docas.tscn)
combina GridMap, MultiMesh, um farol emissivo e dois emissores de partículas.
A gaivota usa Skeleton3D, Skin e cores por vértice. Em cenas compatíveis de
câmera fixa, a C3D guarda cor e profundidade do cenário por 600 KiB de PSRAM.
[Veja a medição na S31](examples/godot/README.md#custo-na-guition-s31). O plugin de câmeras fixas aceita
projetos que ativem c3d_fixed/s31_export e forneçam um compilador com
--s31-zip e --store-zip. O [exportador de vistas](platforms/godot/postcard.py)
converte um SubViewport transparente em trechos RGB565 para panoramas.
O [recurso de sinais](platforms/godot/addons/c3d_fixed/cue_track.gd)
permite editar sequências de pulsos e pausas por canal.

Abra os [exemplos do Godot](examples/godot) no Godot 4.8. Em **Projeto → Ferramentas**, confira a prévia da C3D, compile para a Guition S31 ou instale no microSD. A cena Pátio demonstra instâncias GLB com textura, AnimationPlayer, colisões e um subconjunto de GDScript compilado para código nativo. Leve a esfera ao alvo para ver como [sinais e um Timer](examples/godot/README.md#programar-os-objetos) criam um anel temporário e controlam o rotor. Fique no marcador por três segundos para ir ao [Cais](examples/godot/cais.tscn). O pacote inclui uma câmera que segue o piloto, um segundo personagem em patrulha, HUD e efeitos sonoros.

### Integrações antigas de câmera fixa

Os adaptadores ES5 abaixo continuam disponíveis para projetos que mantêm um empacotador próprio e para testes no PC. O exportador da C3D para a S31 gera apenas APP1.

Em cenas de câmera fixa, o [plugin C3D Fixed](platforms/godot/addons/c3d_fixed)
desenha dois anéis no piso ao selecionar um [alvo](platforms/godot/addons/c3d_fixed/target.gd)
ou uma saída. **Reach** define o alcance e **Free Radius** indica até onde
a direção da personagem deixa de importar. **Offset** desloca o centro no
plano X e −Z da sala. Em sobreposições, **Priority** decide primeiro e a
distância desempata. O [seletor](platforms/godot/addons/c3d_fixed/targeting.gd)
roda no Godot e pode ser compilado em ES5 com [compile_resource](platforms/godot/rules.py).

Para tabuleiros, use [C3DGrade](platforms/godot/addons/c3d_fixed/grid.gd)
em um nó Control. Ajuste **Cells** e **Inset** e passe o retângulo de
`Author.controls` para `areas(rect, errors)`. Cada alvo contém centro X e Y,
largura e altura em pixels. O [canvas](platforms/godot/addons/c3d_fixed/canvas.gd)
oferece `cursor_grade(index, dx, dy, columns, total)` para circular por
linha e coluna. O compilador ES5 aceita `posmod` para os dois sentidos.

[C3DCycle](platforms/godot/addons/c3d_fixed/cycle.gd) repete canais numerados
a partir de zero com pesos inteiros opcionais. Use **Ensaiar ciclo** ou
clique na régua do Inspetor. Passe o resultado de `describe(limite, erros)` e
o tempo em milissegundos a [cycle_at](platforms/godot/addons/c3d_fixed/cycles.gd).
O [grafo de foco](platforms/godot/addons/c3d_fixed/focus_graph.gd) gera e valida
a navegação em quatro direções a partir dos retângulos de Control. Em mapas
com saídas recíprocas, [shortest_path](platforms/godot/addons/c3d_fixed/routes.gd)
desempata os caminhos da mesma forma na ida e na volta e evita atalhos
bloqueados. O canvas inclui `barra` para medidores. O compilador ES5 aceita
`clampi` e Array.count com um argumento.

Para ensaiar uma cena salva na S31, indique em `c3d_fixed/device_preview` um
JSON com `name`, `packageName` e `scenes` (uma lista de cenas ou pastas em
`res://`). O [painel](platforms/godot/addons/c3d_fixed/device.gd) mostra a
cena e a pasta do aplicativo de ensaio. O compilador do projeto deve aceitar
`--scene res://caminho.tscn`, validar a cena e isolar as gravações. Em uma
cópia do preset, escolha **C3D → Preview Scene** para exportar o ZIP de
depuração sem placa. Deixe o campo vazio para o jogo completo.

Em salas de câmera fixa, instancie modelos articulados em `Objetos`.
Anexe [state_prop.gd](platforms/godot/addons/c3d_fixed/state_prop.gd) a
cada instância, escolha um marco salvo e um clipe sem repetição. Chame
`sync(flags)` ao entrar na sala e quando os marcos mudarem. A primeira
chamada restaura a pose. `Author.room()` exporta as cenas e transformações
em `props`. Preencha `model` com o nome do modelo empacotado e inclua
[state_props.js](platforms/godot/state_props.js) no adaptador da S31.
Chame `c3dStateProps(g)` uma vez por sala e passe os marcos à função
devolvida. A presença da chave indica um marco ativo.

Defina `c3d_fixed/actors` como um `PackedStringArray` com os caminhos das
cenas salvas dos atores. Em **Projeto → Ferramentas → C3D - Ensaio de
animações**, gire a [prévia](platforms/godot/addons/c3d_fixed/rehearsal.gd)
e avance quadro a quadro ou clique em um marcador do AnimationPlayer.
O [exportador](platforms/godot/addons/c3d_fixed/author.gd) inclui os tempos
em milissegundos e calcula a posição local no piso (X, −Z) dos marcadores
com nome de osso. Use durações de quadros inteiros na taxa de amostragem
do clipe marcado.

Para mostrar um acessório no ensaio, associe o caminho da cena do ator em
`c3d_fixed/props` a um dicionário com `bone`, `scene` e uma lista opcional de
`clips`. A prévia prende uma instância temporária ao osso escolhido. Durante
a partida, o jogo controla os acessórios.

O [adaptador de luzes](platforms/godot/addons/c3d_fixed/lighting.gd) converte
luzes de cone, pontuais e direcionais e transformações locais de acessórios
para as coordenadas da C3D. O [recurso de água](platforms/godot/addons/c3d_fixed/water.gd)
oferece um shader de prévia no Godot e valida os parâmetros da água na C3D.
O jogo escolhe as posições na lista de luzes dinâmicas e aplica os parâmetros
da água. Os fundos pré-renderizados conservam a iluminação original.

Edite um [efeito sonoro](platforms/godot/addons/c3d_fixed/sfx.gd) no
Inspetor para mudar frequência e duração, inserir ou remover trechos e
ouvir as versões do Godot e da S31. Use `describe(errors, label)` para
validar o limite de 24 trechos e 3 segundos e exportar os pares de
frequência e duração para `System.sfx`. A prévia da S31 usa o perfil
do codec a 16 kHz. O jogo controla prioridade e reprodução.

O [canvas compartilhado](platforms/godot/addons/c3d_fixed/canvas.gd) registra
comandos para um Control do Godot e o [desenho na S31](platforms/godot/canvas.js).
Use `anel` para contornos circulares e `linhas` para quebrar o texto entre
palavras. Ajuste `altura_fonte` na prévia conforme o tamanho em pixels da
fonte de destino.

## Compilar para o CelerOS

Com o compilador RISC-V do ESP-IDF instalado e uma cópia do CelerOS, execute
`bash platforms/celeros/build.sh /caminho/do/CelerOS`. O script gera e verifica **`build/Orbit-APP1/`**. A placa precisa do [perfil experimental CLRN](https://github.com/Celer-Brasil/CelerOS/blob/main/boards/guition-s31/README.md#experimental-clrn-loader-from-microsd-or-littlefs). Use apenas código, pacotes e cartões confiáveis em bancada. O código nativo roda com privilégios. O firmware padrão desativa o carregador.

Veja o [app Orbit](examples/orbit/main.cpp), a [entrada C++](engine.cpp) e o [guia de contribuição](CONTRIBUTING.md).

## Licença

A C3D nasceu no CelerOS. A engine e os cabeçalhos da ABI do CelerOS incluídos aqui são distribuídos sob a [GNU GPL v3](LICENSE).
