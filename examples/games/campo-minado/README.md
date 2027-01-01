# Campo Minado Godot

Abra todas as casas que **não escondem minas**. Port polido do
[Minesweeper de Awfy](https://github.com/Awfyboy/Minesweeper) (MIT) para a tela de
1024 × 600 da Guition S31, em Godot 4.8, com a interface em português do patch
`tests/fixtures/campo-minado.patch` refeita para toque.

## Como jogar

- **Toque** abre a casa. Se ela não tem minas vizinhas, a abertura se espalha até os números.
- **Segure o dedo** (450 ms) ou ligue o botão **Bandeira** e toque para marcar uma mina.
- **Godot no PC:** clique esquerdo abre, direito marca.
- A primeira jogada é sempre segura: as minas só são sorteadas depois dela, longe dela.
- Você vence quando só restam fechadas as casas com mina; o relógio começa na primeira jogada.

| Dificuldade | Grade | Minas | Casa |
| --- | --- | ---: | ---: |
| Fácil | 9 × 9 | 10 | 40 px |
| Médio | 16 × 16 | 40 | 30 px |
| Difícil | 30 × 16 | 99 | 26 px |
| Personalizado | 4–16 × 4–30 | 5 até casas − 9 | 40, 30 ou 26 px |

**PERSONALIZAR** usa passos de − e + (linhas e colunas de 1 em 1, minas de 5 em 5); cada
ajuste começa outra partida com a grade nova. **Novo jogo** repete a grade atual. O
**COMO JOGAR** no painel lembra os dois gestos.

## Exportar

Na raiz da C3D:

```sh
# Perfis ES5 e APP1 (Loja e microSD) e lint da Loja
export GDNC=/caminho/do/gdnc
.venv/bin/python examples/store.py campo-minado --apps-dir build/store/apps

# Só o APP1, em C++ nativo
.venv/bin/python platforms/godot/export.py examples/games/campo-minado --native-app --zip build/campo-minado.zip
```

`c3d.export.json` guarda `"runtime": "app1"` e o empacotador remove a opção para gerar o
pacote da Loja. O projeto passa nos dois perfis com 0 erros e no lint da Loja.

## Screenshots

```sh
~/.local/bin/godot --headless --path examples/games/campo-minado --import
xvfb-run -a -s '-screen 0 1024x600x24' ~/.local/bin/godot --path examples/games/campo-minado \
  --resolution 1024x600 --fixed-fps 60 -s examples/shots.gd -- build/shots/campo-minado \
  '5:::facil' '2:_abrir_id:40:facil-aberto' '2:_on_hard_pressed::dificil' \
  '2:_abrir_id:255:dificil-aberto' '2:_modo_bandeira:true:modo-bandeira' \
  '2:_abrir_id:0:modo-bandeira-2' '2:_demo_derrota::derrota' \
  '2:_on_easy_pressed::facil-de-novo' '2:_demo_vitoria::vitoria'
```

`examples/shots.gd` chama um método da cena raiz com um argumento. Além dos métodos dos
botões (`_on_easy_pressed`, `_on_medium_pressed`, `_on_hard_pressed`, `_on_new_game_pressed`,
`_on_rows_plus`, ...), a raiz expõe `_abrir(col, lin)`, `_bandeirar(col, lin)`,
`_abrir_id(indice)`, `_bandeira_id(indice)`, `_modo_bandeira(ligado)`, `_demo_derrota()` e
`_demo_vitoria()`. O índice é `linha * colunas + coluna`.

## Truques de desempenho

- **Pool fixo de 480 casas.** As 30 × 16 casas do difícil nascem uma única vez em
  `_ready()`, ocultas, e cada partida só muda `visible`, `position`, `size` e
  `texture_normal` delas. Nada é instanciado ou destruído durante a partida: no ES5 da
  S31, instanciar 288 casas custava cerca de 1 s por troca de dificuldade.
- **Por que o pool não está no `main.tscn`.** O exportador grava cada nó da cena em
  `scenes.js`, mais de 600 bytes por `TextureButton` instanciado. Numa cópia de teste com
  as 480 casas estáticas, o `scenes.js` saiu de 17 KB para 312 KB, e a Loja recusa acima de
  128 KB na soma minificada de todos os `.js` (Maré Alta e este projeto usam uns 89 KB).
  Com o pool criado no `_ready()` o pacote cabe no limite, e a troca de dificuldade
  continua sem instanciar nada.
- **Três conjuntos de texturas (40, 30 e 26 px)** em vez de um escalado: os dois perfis
  desenham cada textura no tamanho natural, e 30/40 e 26/40 são escalas fracionárias, com
  artefatos no APP1. O gerador é `tools/make_sprites.py`; as 39 faces ocupam cerca de
  41 mil pixels do atlas de 1024 × 1024.
- **Abertura em cadeia com pilha explícita**, sem recursão, e vizinhos calculados por
  deslocamentos com verificação de bordas em vez de cópias da grade.
- **HUD só muda quando o valor muda**: `Minas` e `Tempo` comparam o texto novo com o
  anterior antes de atribuir. O tabuleiro fica parado entre toques, então o redesenho
  parcial cuida do resto.
- Sem física, sem `SubViewport`, sem autoloads; o autoload `SignalBus` do original virou
  uma chamada direta da casa ao jogo (`tile.game`).

## Medição na S31

Medido na Guition S31 (CelerOS 1.22.0, API 70) com `celerctl top`, no
Difícil (16 × 30, 99 minas):

| Perfil | Tabuleiro parado | Cada toque | Present |
| --- | --- | --- | ---: |
| ES5 | 1 quadro/s (o relógio) | redesenha a tela | 0,2–0,4 ms |
| APP1 | 1 quadro/s (o relógio) | redesenha as casas que mudaram | 0,4 ms |

Abrir o centro do Difícil rodou sem erro nos dois perfis; no APP1 a partida
também foi levada até "Explodiu!".

## Licença

MIT, do original de Awfy, com a atribuição em [LICENSE.md](LICENSE.md). A arte nova
(`sprites/`, `icon.svg`) segue a mesma licença.
