# PinPal Bowling

Port do **PinPal Bowling** ([Dechode/Bowling-Game](https://github.com/Dechode/Bowling-Game),
MIT, revisão `960483a`) para a Guition S31: dez rodadas de boliche em 3D,
menu de toque em português, placar e medidor de força, tudo na tela de
1024 × 600. A lógica do jogo (bola, pinos, câmera, pontuação) é a original.

## Como jogar

- **Godot (PC):** A e D deslocam a bola, ← e → giram a mira, espaço carrega o
  arremesso. Segure e solte para lançar.
- **S31 (toque):** à esquerda da tela, desloque a bola; à direita, gire a mira.
  Segure o botão amarelo até a barra encher e solte. Dois dedos no centro saem.

Cada rodada tem dois arremessos. Derrubar os dez pinos no primeiro vale
**Strike!** e 30 pontos; no segundo, **Spare!**. O jogo volta ao menu depois
da décima rodada. Em **Créditos**, arraste o texto ou o indicador dourado.

## O que mudou em relação ao original

Os sete ajustes de `tests/fixtures/pinpal/` são aplicados na ordem do teste
(`tests/godot_bowling.py`): `timeout` (correção do arremesso curto), `menu`,
`hud`, `cover`, `lights`, `club` e `meter`. Entram também os SVGs que eles
referenciam (`club.svg`, `track/power/marks.svg`, `pins/glow.svg`).

Para caber em 1024 × 600 sem cortar nada, `scenes/main_menu.tscn` e o HUD de
`scenes/alley.tscn` foram reorganizados em 1:1 (o layout dos patches foi
desenhado para 1600 × 900):

- **Menu:** painel em 40–400 × 36–564, botões de 320 × 72/64, título a 33 px,
  dica a 15 px, ilustração em 424–992 × 48–544. Os painéis de créditos abrem
  em 440–964.
- **Pista:** cartaz do placar em 32–372 × 24–128, medidor de 292 × 24 (as
  margens de nove regiões, 10 + 10, cabem sem esmagar), "Rodada N" a 20 px e
  "N pts" a 28 px. O selo de "Strike!" fica em 392–632 × 164–266.
- **Colunas de toque:** no APP1 3D os botões ficam sobre o mundo, com a área de
  toque em x ≤ 112 e x ≥ 912 (esquerda: centros em y 222 e 378; direita: y 144,
  300 e 456). Cartaz e selo evitam essas faixas.
- **Fontes:** cada tamanho de fonte rasteriza o alfabeto inteiro no módulo, e
  o APP1 tem teto apertado de imagem. Os textos usam só cinco tamanhos
  (33, 20, 15, 13 e 28 px), os mesmos que o build validado na placa tinha em
  tela com a base de 1600 × 900.
- **Som dos pinos:** o original carregava 13 amostras em runtime, uma por
  caminho de `hit_sound_paths`. No APP1 `load()` devolve a própria string, e
  atribuí-la ao `stream` encerra o aplicativo (erro 104) na primeira batida;
  o banco de sons também só leva o que a cena referencia. Cada pino toca o
  `stream` da sua cena (`footstep04.ogg`) com `pitch_scale` entre 0,9 e 1,15.

## Exportar

```sh
# APP1 para a Loja e o microSD, com validação pelo SDK
.venv/bin/python examples/store.py pinpal --apps-dir build/store/apps

# Apenas o ZIP nativo para o microSD
GDNC=/caminho/gdnc .venv/bin/python platforms/godot/export.py examples/games/pinpal --zip build/pinpal-app1.zip
```

O `c3d.export.json` guarda o perfil completo (`runtime: app1`, escala 2, toque,
160 nós, 1152 KiB para o Bullet, pintura rápida e `profile`); o empacotador
remove `runtime` para gerar o pacote da Loja.

**Histórico do perfil ES5 descontinuado.** O padrão deste jogo é o APP1. Em 2026-12-31 o perfil ES5
passou a exportar este projeto depois de cinco correções na C3D, e o pacote
chegou a rodar na S31 a 7,3 FPS (`C3D FPS 7.26 tree_ms 88.2 render_ms 47.1`),
contra 10 a 13 FPS do APP1:

- `TextureProgressBar` com `nine_patch_stretch` (o medidor de força) virou as
  três camadas em nove fatias no atlas;
- o atlas ganhou glifos só do projeto (ASCII e os acentos dos textos), o
  `TextureRect` maior que a tela recortado à viewport, as camadas paradas do
  menu fundidas numa imagem e um empacotador por horizonte — eram 2,41 M px
  para 1,72 M de espaço;
- `scenes.js` saiu de 737 KB para 185 KB: o `require()` da S31 recusa módulo
  acima de 256 KB. Números com seis dígitos e a malha de colisão repetida das
  cinco pistas como uma variável só.

Limites que restam no ES5: o som de rolamento (OGG) fica mudo; a interface é
desenhada a 0,78 com faixas laterais para os botões; o motor 3D precisa de um
bloco contínuo de ~2,9 MB de PSRAM e, depois de muitos apps abertos, o
carregador recusa com "PSRAM cheia" até reiniciar a placa; e a ilustração do
menu, fundida no atlas, não apareceu na placa (aparece na prévia do PC) — a
conferir. As medições de ES5 correspondem ao exportador anterior.

## Truques de desempenho

Resumo do que o pipeline da C3D já aplica e do que o perfil liga
(detalhes em `docs/godot-bowling.md`):

- **Escala 2:** a pista é renderizada em 512 × 300 e ampliada; a interface fica
  em 1024 × 600. Para uma variante mais rápida não há segundo projeto: exporte
  com `C3D_APP_SCALE=4` na época da exportação e a pista sai em 256 × 150.
- **Pintura rápida** (`fast_paint`): atualização por faixas e um laço de cores
  sólidas separado da interpolação. No replay da S31, 25% menos tempo de desenho
  e 3% menos nos quadros integrais; na comparação final, −15,6% em desenho 3D.
- **160 nós e 1152 KiB de Bullet:** a pista usa 125–126 nós; a reserva cobre o
  pico medido de 545 KB. 640 KiB falha com erro 70 ao montar a pista; 1280 KiB
  exige um bloco contíguo maior do que a PSRAM fragmentada costuma oferecer.
- **Geometria:** o redutor baixa 13.362 para 4.866 triângulos e mantém as
  colisões; 4.284 faces com cor de paleta viram cor sólida e liberam textura
  para a bola e o fundo; 320 triângulos opacos repetidos são removidos.
- **Luzes:** as oito luzes da pista ficam ativas, com 11 sombras de contato e
  um índice convexo compartilhado pelos dez pinos (1.438 B).
- **Física:** 60 passos por segundo, no máximo oito por quadro; os raios dos
  pinos só são consultados no último passo, o que cortou as chamadas à ponte de
  464 mil para 236 mil numa partida de oito passos por quadro.
- **Toque:** `move_left,move_right:turn_left,turn_right,launch` põe os botões
  nas colunas laterais, sobre o mundo, sem reservar faixas laterais como no 2D.
  O grupo `c3d_hide_touch` na raiz do menu esconde a sobreposição no Android.
- **`profile: true`** liga as janelas de três segundos do `C3D_PROFILE`
  (`fps_x100`, `solver`, `draw`, `other`).
- **Fontes:** ver "O que mudou". Cada face custa um alfabeto inteiro.

## Medição na S31

Medido na Guition S31 (CelerOS 1.22.0, API 70) com `celerctl top` e as janelas
de três segundos do `C3D_PROFILE` no `kern.log`, no menu e na pista parada:

| | APP1 |
| --- | ---: |
| Quadros por segundo | 10–13 FPS |
| Tempo por quadro | 96–100 ms |
| Desenho 3D (`draw`) | 63 ms |
| Interface (`ui`) | 14 ms |
| Física (`solver`) | 3,8 ms |
| Present | 0,5–1,1 ms |

O limite é o rasterizador por software, não a física nem a tela: `main` fica
em 95 % e a tarefa `clrn-video` em 60 %, com 2.798 de 4.546 triângulos visíveis.
Uma partida de três arremessos (4, 0 e 6 pinos) rodou sem erro no `kern.log`.

## Licença

MIT, do original de Dechode, com a atribuição em [LICENSE.md](LICENSE.md).
