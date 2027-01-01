# Exemplos da C3D

A pasta tem três grupos, separados por papel:

| Grupo | Onde | O que é |
| --- | --- | --- |
| **Jogos** | [`games/`](games) | produtos da Loja do CelerOS: projetos Godot 4.8 exportados no perfil **APP1** |
| **Demonstrações da engine** | [`godot/`](godot), [`atol/`](atol), [`orbit/`](orbit), [`enxame/`](enxame), [`shaders/`](shaders) | cenas de teste de recursos, sem compromisso de serem jogos |
| **Ferramentas** | [`store.py`](store.py), [`publish.sh`](publish.sh), [`icon.gd`](icon.gd), [`shots.gd`](shots.gd) | empacotamento, publicação, ícone e capturas de tela |

## Jogos (`games/`)

Todos seguem o mesmo padrão: Godot 4.8, tela de 1024 × 600 com toque em primeiro lugar, teclado para jogar no PC,
`c3d.export.json` com `"runtime": "app1"` (GDScript e árvore compilados pelo GDNC em C++/RISC-V), `store.json` com os
dados da Loja, `icon.svg`, `README.md` e `LICENSE.md`. Abrem no editor e rodam no PC e no Android. O guia dos jogos,
com as regras de interface e as medições na placa, está em [`docs/godot-examples.md`](../docs/godot-examples.md).

| Pasta | Jogo | Tipo | Origem e licença |
| --- | --- | --- | --- |
| [`mare-alta/`](games/mare-alta) | Maré Alta | navegação 2D | tema próprio da C3D, GPL v3 |
| [`pong/`](games/pong) | Pong | arcade, 1–2 jogadores | demonstração oficial do Godot, MIT |
| [`snake/`](games/snake) | Snake | arcade | snake.gd de MCMLXXXV, CC0 |
| [`campo-minado/`](games/campo-minado) | Campo Minado | puzzle | Minesweeper de Awfyboy, MIT |
| `2048/` (em desenvolvimento) | 2048 | puzzle | port do 2048 ES5 do CelerOS, GPL v3 |
| `breakout/` (em desenvolvimento) | Breakout | arcade | port do Breakout ES5 do CelerOS, GPL v3 |
| `tic-tac-toe/` (em desenvolvimento) | Tic Tac Toe | puzzle, 1–2 jogadores | port do Tic Tac Toe ES5 do CelerOS, GPL v3 |
| `runner-2d/` (em desenvolvimento) | 2D Runner | corrida infinita | port do 2D Runner ES5 do CelerOS, GPL v3 |
| [`archipel/`](games/archipel) | Archipel | plataforma 3D | demonstração oficial do Godot, MIT |
| [`pinpal/`](games/pinpal) | PinPal Bowling | esporte 3D | Bowling-Game de Dechode, MIT |

Os oito primeiros são 2D (sem Bullet) e os dois últimos são 3D. Os quatro ports de 2027-01-01 nasceram em ES5 na
CelerOS-OpenApps e foram reescritos em Godot para o APP1; os ES5 originais continuam na CelerOS-OpenApps.

## Demonstrações da engine

| Pasta | O que mostra |
| --- | --- |
| [`godot/`](godot) | o addon [`addons/c3d`](godot/addons/c3d) e as cenas Pátio, Docas e Cais: GLB texturizado, `AnimationPlayer`, câmera, colisões, sons e GDScript compilado |
| [`atol/`](atol) | mundo aberto 3D: velejo, exploração a pé, crafting, patrulhas A*, combate naval, ciclo dia/noite, sombras e reflexos |
| [`orbit/`](orbit) | câmera livre com reflexos e ondulação na água, em JavaScript sobre [`c3d.js`](../c3d.js) |
| [`enxame/`](enxame) | enxame em C++ puro para a S31, sem Godot |
| [`shaders/`](shaders) | `bands.inc`, shader de exemplo do runtime |

## Empacotar e publicar um jogo

A partir da raiz da C3D, com o [ambiente](../docs/godot-projects.md) e o `GDNC` configurados:

```sh
# conferir o perfil APP1 (0 erros, 0 avisos)
.venv/bin/python platforms/godot/export.py examples/games/pong --native-app --check

# pasta da Loja em ../CelerOS-OpenApps/apps/<Nome> e ZIP do microSD em build/store/
.venv/bin/python examples/store.py pong snake --store-only
.venv/bin/python examples/store.py pong --app1-only

# o mesmo, mais o --dry do celerhub; --publicar envia depois do commit dos pacotes
bash examples/publish.sh pong snake
bash examples/publish.sh --publicar pong snake
```

O [`store.py`](store.py) lê o `store.json` do jogo, exporta o APP1, reescreve o `app.json` (nome, pacote, versão,
descrição, changelog) e gera o `icon.png` da Loja a partir do `icon.svg`. O [`shots.gd`](shots.gd) captura telas no PC
para conferir o visual antes de ir à placa:

```sh
OUT=$PWD/build/shots/pong; mkdir -p "$OUT"
xvfb-run -a -s '-screen 0 1024x600x24' ~/.local/bin/godot --path examples/games/pong --resolution 1024x600 \
  --fixed-fps 60 -s "$PWD/examples/shots.gd" -- "$OUT" '30:::menu' '2:_on_one_player_pressed::jogo'
```

## English

`examples/games/` holds the Store games (Godot 4.8 projects exported as native APP1 for the Guition S31; see
[`docs/godot-examples.md`](../docs/godot-examples.md), in Portuguese). `examples/godot`, `atol`, `orbit`, `enxame` and
`shaders` are engine demos. `store.py` and `publish.sh` package and publish a game; `icon.gd` and `shots.gd` render its
Store icon and capture screenshots.
