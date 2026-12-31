# Snake Godot

Port do [snake.gd](https://github.com/MCMLXXXV/godot-snake-game) de MCMLXXXV (CC0)
para a tela de 1024 × 600 da Guition S31. A cobra só vira para a esquerda ou para
a direita, dá a volta nas bordas do tabuleiro e cresce a cada maçã que come.

## Como jogar

- **S31 e Android:** toque nas setas grandes da coluna da direita. Cada toque vira
  a cobra uma vez. O botão de pausa fica no canto superior direito. Dois dedos saem.
- **Godot:** as setas ou A e D viram a cobra, P ou Esc pausa.

Cada maçã vale 5 pontos. A cada 25 pontos o passo encurta 0,02 s, de 0,2 s até
0,08 s. Morder o próprio corpo acaba com a partida. O recorde fica guardado no
aparelho e aparece no título, na coluna do jogo e na tela de fim. Toda partida
começa com **Prepare-se**: dois segundos parados, nos quais já se pode virar.

## Tabuleiro e controles

- Grade de **25 × 14 casas de 32 px** (800 × 448) num `Panel` com moldura, à
  esquerda. A coluna da direita (180 px) traz Pontos, Recorde, a pausa e as setas.
- A cobra é um **pool de 80 `Sprite2D`** criados ocultos na cena e reutilizados. A
  cada passo a cauda vira o pescoço e a cabeça anda uma casa: só dois sprites mudam
  de lugar, e nada é instanciado durante a partida. Com o pool cheio a cobra
  continua comendo e pontuando, mas para de crescer.
- A cabeça tem **quatro sprites**, um por direção, em vez de rotação: o APP1 não
  gira `Sprite2D` nem troca a textura de um sprite em tempo de execução.
- Virar é aceito **uma vez por passo**. O segundo vira antes de a cobra andar é
  ignorado, para o corpo nunca voltar sobre si mesmo.
- Os dois autoloads do original (`Data` e `Global`) viraram o recorde no script
  da cena única, gravado em `user://record.json` com uma chave inteira.

## Exportar

```sh
# Perfil ES5, o aceito pela Loja do CelerOS: escreve em ../CelerOS-OpenApps/apps/Snake Godot
.venv/bin/python examples/store.py snake

# Perfil APP1, em C++ nativo, para instalar pelo microSD
GDNC=/caminho/gdnc .venv/bin/python platforms/godot/export.py examples/snake --zip build/snake.zip
```

O projeto passa nos dois perfis: `c3d.export.json` guarda `"runtime": "app1"` e o
empacotador remove a opção para gerar o pacote da Loja. As setas são
`TextureButton` com `pressed` e `action_mode` no toque, uma virada por toque.

## Truques de desempenho

- **Nada muda dentro do `_process`.** Ele só lê o teclado. O jogo anda num `Timer`
  (5 Hz no começo, no máximo 12,5 Hz), então a tela só é refeita a cada passo.
- **Por passo, só dois sprites mudam de posição.** No APP1 o retângulo sujo é a
  união da cabeça com o segmento reciclado. Pontos e Recorde só são reescritos ao
  comer e no fim da partida.
- **Sem física, sem `SubViewport`, sem autoloads.** O fundo vem da
  `default_clear_color` e o tabuleiro é um `Panel` de cor sólida: nenhuma imagem
  grande é copiada a cada quadro.
- **A comida nasce por um laço `for`** sobre as 350 casas, comparando com as casas
  da cobra (até 81), apenas quando a cobra come.

## Medição na S31

Medido na Guition S31 (CelerOS 1.22.0, API 70) com `celerctl top`, no começo
da partida (5 passos por segundo):

| Perfil | Quadros por segundo | Present por passo |
| --- | ---: | ---: |
| ES5 (Loja) | 3–6 FPS | 1,2–2,1 ms |
| APP1 (microSD) | 3–6 FPS | 0,2 ms |

A cobra só muda de posição a cada passo, então os quadros por segundo seguem o
ritmo do jogo, não o da tela: um quadro por passo. O ritmo máximo (12,5 passos
por segundo) não foi levado até o fim da partida na placa.

## Licença

CC0 1.0 Universal, como o original, com atribuição a MCMLXXXV. Os botões de toque
vêm do exemplo Maré Alta da C3D e seguem a GPL v3. Veja [LICENSE.md](LICENSE.md).
