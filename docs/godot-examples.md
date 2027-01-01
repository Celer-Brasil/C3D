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

## Exportação nativa

O [APP1](godot-native-app.md) é o único formato de exportação para a S31. O empacotador compila o jogo uma vez e usa o mesmo módulo na pasta da Loja e no ZIP para o cartão. Use `--store-only` para gerar apenas a pasta da Loja ou `--app1-only` para gerar apenas o ZIP. Para testar sem alterar a pasta da Loja, use `--apps-dir build/loja-local`.

```sh
export GDNC=/caminho/do/gdnc
.venv/bin/python examples/store.py mare-alta pong campo-minado snake archipel pinpal
```

O [empacotador](../examples/store.py) usa os metadados de `store.json`, inclui o ícone na pasta da Loja e executa o validador do SDK. O destino padrão é `../CelerOS-OpenApps/apps/<Nome>/`.

```sh
bash examples/publish.sh mare-alta pong  # validação sem publicação
bash examples/publish.sh mare-alta pong snake campo-minado archipel pinpal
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
