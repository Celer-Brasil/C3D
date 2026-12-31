# Pong

O clássico **Pong** para a tela de 1024 × 600 da Guition S31, feito a partir da
demonstração oficial *Pong with GDScript* do Godot (MIT). O port acrescenta
menu, placar até 7 pontos, CPU, dois jogadores no mesmo aparelho, pausa e
telas de vitória. Os textos estão em português.

## Como jogar

- **Objetivo:** faça 7 pontos antes o adversário. A bola acelera com o tempo e
  a cada rebatida; acerte com a ponta da raquete para devolver em ângulo.
- **S31 (toque):** arraste o dedo. A metade esquerda da tela manda na raquete
  esquerda; a metade direita, na raquete direita. A raquete vai para a altura
  do dedo. Toque em **Pausa** (topo, no centro) para pausar.
- **Teclado:** W e S movem a raquete esquerda; as setas movem a direita. No
  modo de 1 jogador, W, S e as setas movem a sua raquete. P ou Esc pausa.
- **1 Jogador:** você fica na raquete ciano, à esquerda. A CPU segue a bola com
  velocidade máxima limitada e mira um pouco fora do centro: rebate tudo enquanto
  a bola é lenta, mas erra os ângulos fechados quando a partida aquece.
- **2 Jogadores:** cada um arrasta no seu lado. O CelerOS atende um toque de
  jogo por vez, e dois dedos ao mesmo tempo fecham o aplicativo, então os dois
  jogadores dividem a vez de encostar na tela.

## Exportar

A partir da raiz da C3D:

```sh
# Os dois perfis de uma vez, mais o lint da Loja: ES5 em --apps-dir e APP1 em build/store/pong-app1.zip
.venv/bin/python examples/store.py pong --apps-dir build/store/apps

# Só o perfil ES5, o aceito pela Loja do CelerOS
.venv/bin/python examples/store.py pong --no-app1

# Só o APP1 (C++ nativo, microSD); GDNC é obrigatório
export GDNC=/caminho/para/gdnc
.venv/bin/python platforms/godot/export.py examples/pong --native-app --zip build/pong.zip
```

`c3d.export.json` guarda `"runtime": "app1"` e o empacotador remove a opção
para gerar o pacote da Loja. O projeto passa no `--check` dos dois perfis sem
erros nem avisos. O controle de toque é próprio (`_input` com arrastar), por isso
o perfil não usa a opção `--touch` de botões virtuais.

## Truques de desempenho

- **Física da demonstração original:** tudo é `Area2D` com sinais `area_entered`
  ligados no `.tscn`, sem `RigidBody2D` (o APP1 não tem Box2D). A bola se move em
  `_process` com `delta` limitado a 40 ms; as paredes têm 40 px de espessura e as
  raquetes 22 px, para a bola nunca atravessar um colisor entre dois quadros.
- **Nada nasce nem morre durante a partida:** menu, HUD e telas de pausa e
  vitória já existem na cena e só alternam `visible`.
- **HUD barato:** o placar só muda `.text` quando um ponto é marcado. A rede é um
  `TextureRect` estático e o fundo vem da `default_clear_color`, sem
  `ColorRect` de tela cheia. Um quadro de jogo tem só nove comandos de desenho.
- **Controle por toque sem botões:** o arrastar do dedo é lido em `_input`
  (`InputEventScreenTouch` e `InputEventScreenDrag`), o mesmo caminho nos dois
  perfis; não há texturas de botão pressionado para redesenhar.
- **APP1:** só se redesenha a união do que mexeu (bola e raquetes); o placar e a
  rede só entram quando a bola passa por cima.
- **ES5:** o compositor parcial por regiões só vale para sessões sem texto nem
  controles. Qualquer `Label` ou `Button` visível (o menu já na primeira tela)
  faz o renderizador voltar ao desenho integral pelo resto da sessão
  (`platforms/godot/draw2d.js`, `partial = false`). Por isso o pacote da Loja
  redesenha a tela inteira em cada quadro em que a bola mexe. Se as medições
  pedirem os ~100 FPS do Pong original, o caminho é um modo sem texto (placar
  com sprites de sete segmentos e menu em imagens), que não foi feito aqui.

## Medição na S31

Medido na Guition S31 (CelerOS 1.22.0, API 70) com `celerctl top`, com a
bola em jogo:

| Perfil | Quadros por segundo | Present |
| --- | ---: | ---: |
| ES5 (Loja) | 13–16 FPS | — |
| APP1 (microSD) | 23 FPS | 0,2 ms |

Os dois ficam longe dos ~100 FPS do Pong original pelo motivo acima: o placar e
os botões obrigam o ES5 a redesenhar a tela inteira a cada quadro e o APP1 a
redesenhar a união da bola com tudo o que ela alcança. A bola a 23 FPS continua
jogável; o modo sem texto não foi feito.

Sugestão de roteiro: `celerctl top` durante uma partida de 1 jogador com a bola
em movimento, nos dois perfis; depois a mesma leitura no menu (nada se mexe) e
na pausa.

## Licença

MIT, como a demonstração original. Veja [LICENSE.md](LICENSE.md).
