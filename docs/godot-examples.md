# Jogos Godot polidos para a S31

Os seis projetos que serviram de teste à engine viraram jogos completos em `examples/`: continuam sendo projetos Godot 4.8, abrem no editor, rodam no PC e no Android, e foram pensados para a Guition S31 — tela de 1024 × 600, toque em primeiro lugar e o mínimo de pixels redesenhados por quadro. Os seis estão na Loja do CelerOS como pacotes APP1 (`main.clrn`): Maré Alta, Pong, Snake Godot e Campo Minado Godot em 1.1.0 (a 1.0.0 saiu em ES5, antes de a Loja aceitar o APP1) e Archipel e PinPal Bowling em 1.0.0. O padrão de todos é o APP1, compilado pelo GDNC; desde 2026-12-31 o Hub (0.15.18+), o publicador e a Loja (3.5.1+) aceitam o pacote APP1, que o `store.py --native` e o `publish.sh --native` geram.

| Jogo | Origem e licença | Controles na S31 |
| --- | --- | --- |
| [Maré Alta](../examples/games/mare-alta/README.md) | menu de tema da própria C3D, GPL v3 | dois lemes de toque, botão de pausa |
| [Pong](../examples/games/pong/README.md) | demonstração oficial do Godot, MIT | arrastar o dedo sobre cada raquete |
| [Campo Minado Godot](../examples/games/campo-minado/README.md) | Minesweeper de Awfyboy, MIT | tocar abre, segurar ou alternar bandeira |
| [Snake Godot](../examples/games/snake/README.md) | godot-snake-game de MCMLXXXV, CC0 | dois botões, virar à esquerda ou à direita |
| [Archipel](../examples/games/archipel/README.md) | Platformer 3D do Godot, MIT | joystick e botões de salto |
| [PinPal Bowling](../examples/games/pinpal/README.md) | Bowling-Game de Dechode, MIT | deslocar, mirar e lançar |

A Loja já tinha um "Campo Minado" e um "Snake" antigos em ES5, e o Hub recusa nome de exibição repetido. Por isso os dois ports trazem "Godot" no nome.

## Dois perfis para o mesmo projeto

| Perfil | Comando | O que é | Para onde |
| --- | --- | --- | --- |
| **APP1 (padrão)** | `export.py examples/jogo --zip saida.zip` | GDScript e árvore compilados pelo GDNC em C++ e RISC-V | **Loja do CelerOS** (`main.clrn`) e microSD, pelo `--deploy` |
| ES5 | `export.py examples/jogo --zip saida.zip` sem `"runtime": "app1"` | árvore e GDScript traduzidos para JavaScript no Duktape | microSD; jogos 2D também na Loja |

O **APP1 é o padrão dos jogos** (decisão de 2026-12-31): o `c3d.export.json` dos seis exemplos guarda `"runtime": "app1"`, então a CLI e o diálogo do editor geram o jogo nativo por padrão. Ele é o perfil mais completo (esqueleto, partículas, `Label3D`, `GridMap`) e o mais rápido: o PinPal roda a 10–13 FPS no APP1 e a 7,3 no ES5. O jogo nativo não carrega o Duktape: nenhum byte de heap de JavaScript, só o módulo compilado.

A Loja passou a aceitar o APP1 em 2026-12-31, em três peças que precisam estar no ar juntas:

- **Hub 0.15.18** (`CelerOS-Server`): a entrada do pacote é o campo `main` do `app.json` (`main.clrn`, sem `main.js`), com as checagens que o carregador da placa faz (cabeçalho de 128 bytes, chip S31, marca `APP1`, uma entrada), `requires ["psram", "native"]`, `boards ["guition-s31"]` e a cota de 12 MiB de módulos nativos. O catálogo e o ZIP único servem a entrada pelo nome certo.
- **Publicador** (`celerhub.py`): as mesmas regras no `publish`, e o `--dry` deixa de exigir `main.js`.
- **Loja do aparelho**: a entrada vem do catálogo e, na instalação, do `app.json` (que vence um catálogo em cache de um app que trocou de entrada); a limpeza de órfãos preserva o `main.clrn` e remove o `main.js` de uma versão anterior em JavaScript.

O firmware da bancada precisa do perfil de jogos: `CONFIG_CELEROS_JS_NATIVE` sem a proteção de PSRAM (`sdkconfig.clrn`) e `CONFIG_CELEROS_NATIVE_APPS` (`sdkconfig.app`, mais `sdkconfig.jobs` para JOB1). O Hub 0.15.19 (API 71) publica e serve o APP1; em produção ele já aceita. O banco de sons e as licenças contam na cota de assets da Loja (256 KiB no total, 128 KiB por arquivo): o PinPal leva 51 KB e o Archipel 227 KB; um jogo com áudio mais longo passa disso e fica para o cartão.

Por isso os exemplos 2D passam nos dois perfis, e o código deles fica na interseção dos dois subconjuntos de GDScript:

- No APP1 2D não há `maxf`, `minf`, `clampf` nem `absf` (só no 3D). Use `clamp`, `maxi`, `mini`, `wrapi` e compare distâncias por eixo.
- O tradutor ES5 recusa `match` com multipadrões e array literal em mais de uma linha dentro de `@onready var`; declare o array vazio e preencha em `_ready()`.
- No ES5, `/` entre inteiros é divisão real: `i / _cols` vira 2,5 onde o APP1 dá 2. Escreva `int(i / _cols)` sempre que o resultado for índice ou linha.
- No APP1, `load(caminho)` em runtime devolve a própria string, e atribuí-la a um `stream` encerra o aplicativo (erro 104). Sons e cenas entram por `preload` ou pela cena; o banco de sons só leva o que a cena referencia.
- Controles de toque são `TextureButton` com `button_down` e `button_up` ligados a uma flag, somada a `Input.is_action_pressed` para o teclado. `TouchScreenButton` só existe no APP1.
- Barras de progresso são dois `ColorRect`: o `ProgressBar` do ES5 não desenha o preenchimento.
- Botões só com texto, estilos só com cor de fundo e raio: o ES5 desalininha ícone com texto e não desenha sombras.

### O que o ES5 ganhou em 2026-12-31

Ao tentar exportar o PinPal em ES5, a engine recebeu seis correções que valem para qualquer projeto (testes em `tests/godot_es5_atlas.py`):

- **Acordes de toque** (`move_forward+jump`) passaram a valer no ES5, não só no APP1 (`touch_controls` com `chords=True` e `input2d.js` separando o `+`).
- `TextureProgressBar` com `nine_patch_stretch`: as três camadas são esticadas em nove fatias no tamanho do controle, como o `NinePatchRect`.
- **Atlas de 1024 × 1024**: as folhas da fonte padrão trazem só a ASCII imprimível e os acentos que os textos e literais do projeto usam (a folha do pad de toque, só as letras dos rótulos); `TextureRect` maior que a tela é recortado à viewport e vira deslocamento; camadas `TextureRect` paradas sob um `Control` sem script são fundidas numa imagem; e o empacotador passou de prateleiras para linha do horizonte (`skyline`). O PinPal saía de 2,41 M px para 1,72 M de espaço.
- **`scenes.js` acima de 256 KB** era recusado pelo `require()` da S31 ("modulo scenes acima de 256 KB"). `compact_module` escreve números com seis dígitos significativos e cada lista numérica grande repetida como uma variável (`var S0=…`), sem mudar o runtime: 737 KB viraram 185 KB.
- A prévia do PC não quebrava mais com bordas de 1 px em escala fracionária.

Limites do ES5 3D na S31 que esses testes mostraram: o motor (`c3d.bin`) precisa de um bloco contínuo de PSRAM (2,9 MB no PinPal) e, depois de muitos apps abertos, o carregador recusa com "PSRAM cheia" até reiniciar; sons em OGG ficam mudos; e a interface é desenhada a 0,78 com faixas para os botões. O estado de cada jogo em ES5 está no README dele: o PinPal exporta; o Archipel ainda não (lista do que falta lá).

```sh
export GDNC=/caminho/do/gdnc
.venv/bin/python examples/store.py mare-alta pong campo-minado snake archipel pinpal
```

O [empacotador](../examples/store.py) exporta o jogo, achata a pasta em `../CelerOS-OpenApps/apps/<Nome>/`, reescreve o `app.json` a partir do `store.json` de cada exemplo (nome, pacote, versão, descrição, changelog), gera o `icon.png` a partir do `icon.svg` e roda o lint do SDK. Sem opção, exporta o ES5 para a Loja (e, sem `--no-app1`, também o ZIP do microSD em `build/store/`). Com `--native`, a pasta da Loja é o APP1 (`main.clrn`, `sound0.bin` e as licenças) e o ZIP do microSD sai da mesma exportação. Para conferir sem publicar:

```sh
bash examples/publish.sh mare-alta pong             # ES5: --dry do celerhub
bash examples/publish.sh --native mare-alta pong snake campo-minado archipel pinpal  # APP1: --dry do celerhub
bash examples/publish.sh --publicar mare-alta pong  # depois de commitar as pastas
```

## Desempenho na S31

O gargalo dos jogos 2D não é o script: é a quantidade de pixels reescritos por quadro. Medido com `celerctl top` na Guition S31 com CelerOS 1.22.0 e API 70:

- Antes da troca de buffers sem cópia, redesenhar a tela inteira a cada quadro dava cerca de 6 FPS em qualquer perfil: cada quadro copiava o framebuffer de trabalho para o painel, 17 a 38 ms só de apresentação. Um `ColorRect` de tela cheia mais três faixas de 1024 px custavam metade do quadro.
- **APP1** redesenha a união de tudo que mexeu e, desde a troca via `acquireFb`, apresenta em 0,2 a 0,4 ms. Só o barco da Maré Alta em movimento: 40 a 62 FPS. Ondas espalhadas ou um relógio mudando todo quadro estendem a união até virar tela cheia. Movimento concentrado e painel só mudando quando o valor exibido muda: 22 a 46 FPS.
- **ES5** sem física 2D usa o modo retido, e qualquer sprite que muda de posição força o redesenho integral; o parcial por regiões só liga com física 2D, por isso o Pong chega a 100 FPS. O que resta é reduzir o que é pintado: fundo pela `default_clear_color`, poucos sprites, nenhum painel grande se movendo.
- **APP1 3D** (PinPal, Archipel) apresenta em 0,3 a 1 ms e gasta o quadro no rasterizador por software: 60 ms de desenho para 2.700 triângulos visíveis com oito luzes, 10 FPS. A física fica em 2 a 4 ms.
- Nada de alfa parcial em SVG nem escala fracionária em sprites: o APP1 gera máscara cara e o recorte deixa artefatos.

Regras que os seis exemplos seguem: pool de nós pré-criados em vez de instanciar durante a partida, HUD que só muda o texto quando o valor muda, e movimento mantido perto do jogador quando o jogo permite.

| Jogo | ES5 | APP1 |
| --- | ---: | ---: |
| Maré Alta | 10–14 FPS | 22–46 FPS |
| Pong | 13–16 FPS | 23 FPS |
| Campo Minado Godot | 1 quadro por toque | 1 quadro por toque |
| Snake Godot | 1 quadro por passo (5 a 12,5 Hz) | 1 quadro por passo (5 a 12,5 Hz) |
| Archipel | não exporta | 6–10 FPS |
| PinPal Bowling | 7,3 FPS | 10–13 FPS |

Campo Minado e Snake não têm taxa de quadros própria: a tela só muda quando o jogador toca ou quando a cobra dá um passo. Os detalhes de cada jogo estão na seção "Medição na S31" do README dele.

Nos dois perfis nativos o runtime troca buffers com o firmware (`acquireFb`, `CELER_APP_VIDEO_V1`) sem cópia: o 3D já fazia isso, e o 2D passou a fazê-lo em `platforms/godot/aot/canvas.h`, desenhando a interface direto no buffer de trás. O APP1 2D precisa de um bloco contínuo de 4,48 MB na PSRAM; depois de muitos aplicativos abertos sem reiniciar, o maior bloco pode encolher abaixo disso e o carregador recusa o pacote até a placa reiniciar.

## Capturar telas no PC

```sh
~/.local/bin/godot --headless --path examples/games/mare-alta --import
xvfb-run -a -s '-screen 0 1024x600x24' ~/.local/bin/godot --path examples/games/mare-alta --resolution 1024x600 \
  --fixed-fps 60 -s "$PWD/examples/shots.gd" -- build/shots/mare-alta '5:::menu' '2:_on_sail_pressed::jogo' '180:::navio'
```

O [shots.gd](../examples/shots.gd) carrega a cena principal do projeto, espera N quadros (60 equivale a um segundo), chama um método da cena raiz quando o passo pede e grava um PNG por passo. O [icon.gd](../examples/icon.gd) gera o `icon.png` da Loja a partir do `icon.svg`.
