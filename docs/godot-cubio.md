# Cubio na S31

O [Kinematic Character 3D](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/kinematic_character) é uma demonstração jogável do Godot sob licença MIT. O personagem salta entre degraus e elevadores, acompanhado por uma câmera. O teste usa os scripts, recursos e cenas originais. No PC e no Android o jogo usa Godot com Jolt. No CelerOS o executável RISC-V incorpora os dois scripts compilados em oito funções nativas, a árvore de 24 nós, Bullet e o rasterizador da C3D.

## Reprodução

Prepare [GDNC, o SDK do CelerOS e o firmware APP1](godot-native-app.md), as [dependências de física](godot-physics.md) e os [templates de exportação do Godot 4.8](godot-projects.md). Execute na raiz da C3D.

```sh
C3D_PROFILE=1 C3D_APP_SCALE=4 C3D_APP_OPT=3 C3D_APP_MAX_STEPS=16 \
  .venv/bin/python tests/godot_cubio.py --all build/cubio
```

O [teste](../tests/godot_cubio.py) baixa os arquivos listados no [manifesto](../tests/fixtures/cubio/files.json), confere os identificadores Git e importa uma cópia temporária. Para uso offline, acrescente `--local /caminho/godot-demo-projects` com os arquivos originais da revisão indicada, antes da reimportação pelo editor. Sem `--all` o teste gera e verifica somente o pacote temporário da S31 e executa a comparação no PC. Com a opção, grava também o relatório `reference.json`, a licença, o APK de teste e os executáveis de Linux e Windows. O teste não instala nada na placa.

Com uma cópia local do projeto, também é possível usar o exportador diretamente.

```sh
.venv/bin/python platforms/godot/export.py /caminho/3d/kinematic_character \
  --native-app --android-renderer mobile --all build/saidas \
  --touch 'move_left,move_right,move_forward:move_back,jump,move_forward+jump,reset_position'
```

No editor, use a mesma lista no campo de toque do exportador em lote e marque **Jogo em C++ (APP1)**. A vírgula separa os botões e os dois-pontos separam os lados. Em APP1 e Android, `+` aciona as duas ações de uma vez. Assim é possível avançar e saltar com um toque. Na S31, toque com dois dedos no centro para sair.

## Verificação do movimento

A [referência em Godot](../tests/fixtures/cubio/reference.gd) e a [reprodução em C++](../tests/fixtures/cubio/replay.cpp) simulam 12 segundos a 120 Hz no PC. A unidade compilada com sanitizadores executa oito passos por quadro. Em nove instantes o teste compara posição do personagem, posição global da câmera e coordenadas dos elevadores, com tolerância de 1 cm. Compara também os estados de piso e vitória.

O ensaio inclui queda, avanço com salto e reinício. Para isolar cada contato, os dois controladores de teste posicionam o personagem sobre os elevadores nos passos 440 e 840 e dentro da área de chegada no passo 1360. Esses posicionamentos só existem nos testes. Os desvios máximos foram de 1,02 mm no personagem, 0,93 mm na câmera e 0,13 mm nas plataformas. Essa comparação por amostragem não mede o erro na placa.

## Limites da conversão

- O GridMap é estático. O exportador une caixas contíguas alinhadas com a mesma seção, mantendo os vãos. No mapa do Cubio, 256 formas viram 27. Quando a cena excede o orçamento de triângulos, a C3D simplifica chanfros estreitos de blocos e remove faces internas coincidentes. Isso muda o acabamento visual.
- A câmera usa parte de `Transform3D`, `Basis`, `top_level` e `look_at_from_position`. A animação cobre trilhas simples de posição e rotação. As plataformas testadas se deslocam em linha reta.
- O Godot avisa que a malha original do cubo está em formato antigo e usa o caminho textual do material ao encontrar um UID inválido. O importador consegue carregar o recurso.

## Medição na Guition S31

CelerOS 1.22.0, API 70, com entrada APP1. A instalação confirmou os quatro arquivos no microSD. O log do carregador registrou `app heap Duktape=0`. Os testes na placa incluíram queda, avanço com salto, pouso no degrau de 1 m com o limite original e reinício. O contato com os dois elevadores e a vitória foram verificados no PC. O jogo ficou instalado e a placa voltou ao launcher.

| Perfil | Imagem 3D | Compilação | Máximo de passos | FPS observados | Desenho por quadro |
| --- | --- | --- | ---: | ---: | ---: |
| 4 | 256 × 150 | -Os | 8 | 11,43–11,59 | 42,6–43,9 ms |
| 6 | 512 × 300 | -O3 | 8 | 9,14–9,15 | 65,6–66,1 ms |
| 7 | 256 × 150 | -O3 | 8 | 11,51–11,59 | 36,0–36,1 ms |
| 8 | 256 × 150 | -O3 | 16 | 11,60 | 36,2 ms |

As três primeiras linhas são intervalos curtos na posição inicial. A última usa as medianas de 12 janelas de aproximadamente 3 s, incluindo o salto e o reinício, descartada a primeira janela. Os controles continuam em 1024 × 600. O módulo do perfil 8 ocupa 437.376 bytes de imagem e 3.130.140 bytes de BSS. O custo mediano da chamada APP1 foi 54,31 ms por quadro, dos quais 2,17 ms no solver do Bullet. O período entre quadros foi cerca de 86 ms. A diferença inclui o trabalho do sistema fora do módulo e precisa de instrumentação própria.

O projeto pede 120 passos por segundo. Com o máximo original de 8 por quadro, seriam necessários 15 FPS. A 11,6 FPS o limite teórico é 92,8 passos por segundo. Com o teto de 16 o contador mediu mediana de **119,98 Hz** e intervalo de 119,07 a 120,64 Hz. Aumentar o teto permite recuperar tempo em quadros longos, mas aumenta o custo potencial de um quadro. Mantenha o valor do projeto em cenas sem essa necessidade.

- `C3D_APP_MAX_STEPS` substitui o limite apenas no APP1 3D com Bullet e aceita 1 a 32. A frequência do projeto continua igual. O teste de Cubio requer no mínimo 8.
- `C3D_APP_OPT` aceita `s` (padrão), `2` e `3`. A otimização de velocidade aumenta o tamanho do módulo. Confira os [limites do carregador e da Loja](godot-native-app.md#limites-do-carregador) antes de distribuir.
- `C3D_PROFILE=1` inclui o relatório por intervalo. Divida `fps_x100` e `hz_x100` por 100. Os custos médios por quadro estão em microssegundos. O movimento registrado em `body` usa milímetros.

## Cubio Orbit com câmera anticolisão e altímetro

A variante usa o [script de câmera do Platformer 3D](https://github.com/godotengine/godot-demo-projects/blob/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/platformer/player/follow_camera.gd) sem alterações. O raio central encurta a distância até o jogador quando há uma parede. Se apenas um dos raios laterais encontra uma parede, a câmera gira para o lado livre. O personagem é excluído das consultas. A fase e o controle do personagem continuam sendo do Cubio.

O [altímetro](../tests/fixtures/cubio/altitude.tscn) é uma cena editável no Godot. O [script](../tests/fixtures/cubio/altitude.gd) arredonda a coordenada vertical do personagem em metros, limita o valor de 0 a 14 e só atualiza o texto e a barra ao mudar de metro. Edite os estilos de Panel e ProgressBar e as fontes dos dois Labels no Inspetor. A mensagem de chegada foi traduzida. O projeto de referência sem essas adaptações continua disponível executando o teste sem a opção de câmera.

```sh
C3D_PROFILE=1 C3D_APP_NODES=64 C3D_APP_SCALE=2 C3D_APP_MAX_STEPS=16 \
  .venv/bin/python tests/godot_cubio.py --platformer-camera --all build/orbit
.venv/bin/python tests/godot_rays.py --report build/orbit/rays.json
```

Os dois comandos aceitam `--local` com a raiz da mesma revisão do repositório de demos. O primeiro inclui o projeto editável em `cubio-godot.zip`, com o perfil de toque em `c3d.export.json`. O módulo do CelerOS fica em `cubio.zip`, com identificador `NCubioOrbit`. O segundo compara a câmera com o Godot em cinco configurações de obstáculos. Nas 20 amostras com física a 60 Hz, a maior diferença de posição da câmera foi 0,0032 mm. O teste C++ também mantém o primeiro resultado da consulta durante mais 20 segundos simulados e verifica se ele sobrevive à coleta de temporários.

### Medição com a câmera do Platformer na S31

A placa executou 28 nós e nove funções de três scripts nativos, com `app heap Duktape=0`. O arquivo `main.clrn` ocupou 385.508 bytes e usou 3.298.796 bytes de bloco contíguo. O mundo foi renderizado em 512 × 300 e os controles em 1024 × 600. Foram testados avanço com salto, salto vertical, reinício e saída pelo gesto de dois dedos. O aplicativo de teste foi removido após a medição.

| Variante | Quadros redesenhados | FPS de redesenho | Física em Hz | Mediana da UI por quadro |
| --- | ---: | ---: | ---: | ---: |
| Câmera e botões de toque | 95 | 9,87–10,85 | 118,26–121,09 | 7,49 ms |
| Câmera, botões e altímetro | 90 | 9,27–10,27 | 117,66–119,94 | 9,26 ms |

Cada linha reúne três janelas de aproximadamente três segundos com movimento contínuo e redesenho integral. A trajetória e a geometria visível variaram. A diferença de 1,78 ms na mediana da UI é uma estimativa, sem isolar o custo de cada widget. Com o altímetro, a mediana do desenho 3D foi 32,50 ms e a do solver do Bullet foi 2,09 ms. O solver é apenas uma parte da física. As consultas diretas feitas pelo script ficam fora desse contador.

Em repouso o renderizador pode reutilizar a imagem. Em builds com `C3D_PROFILE=1`, divida `redraw_x100` da linha `APP1 split` por 100 para contar atualizações da imagem por segundo, incluindo as parciais. O valor `fps_x100` inclui chamadas que não produziram imagem nova. Nenhum dos dois mede a taxa de varredura do painel. A captura remota durante um salto pode misturar linhas de quadros consecutivos. O replay verifica diretamente o texto do altímetro e o valor da barra nas nove amostras.
