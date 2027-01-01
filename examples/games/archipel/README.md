# Archipel

Plataforma 3D nas ilhas: **recolha as 73 moedas** e derrube os robôs de patrulha
com a mira. É um port da demonstração oficial *Platformer 3D* do Godot
(godot-demo-projects, revisão `64e8cd6d`, licença MIT) para a tela de 1024 × 600
da Guition S31, com os scripts do jogador, dos inimigos, das moedas e do projétil
intactos.

## Como jogar

- **Godot (PC):** W, A, S, D ou as setas movem, Espaço (ou o botão direito do
  mouse) salta, Ctrl (ou o botão esquerdo) atira, R volta à posição inicial. Cair
  da ilha também reposiciona.
- **S31, aplicativo C++ do cartão (APP1):** joystick à esquerda para andar.
  **PULAR** e **ATIRAR** ficam à direita, no meio da tela. A seta dupla no canto
  inferior direito avança e salta com um dedo; o canto superior direito
  reposiciona. Dois dedos no centro saem.

O número sobre a cabeça do robô conta as moedas e fica de frente para a câmera em
qualquer ângulo. Há uma área secreta: a placa avisa quando você a encontrar.

A cena de toque (`touch_screen_ui/`) só aparece em telas sensíveis ao toque, como
a da S31 e a do Android; no PC ela fica oculta e o jogo usa o teclado.

## Exportar

```sh
# Perfil APP1 (padrão), em C++ nativo: Loja e microSD (pasta NArchipel no ZIP)
export GDNC=/caminho/para/gdnc
.venv/bin/python platforms/godot/export.py examples/games/archipel --native-app --zip build/archipel-app1.zip

# Ou pelo empacotador da Loja, que também tenta o perfil ES5 (ver abaixo)
.venv/bin/python examples/store.py archipel --apps-dir build/store/apps
```

O perfil **APP1 passa com 0 erros e 0 avisos** e no `app_lint` do SDK
(`NArchipel: OK`). O módulo `main.clrn` tem 490.032 bytes e o pacote leva
`assets.bin` (100.618 bytes), `sound0.bin` (122.847 bytes) e as licenças do
Bullet. Descompacte o ZIP na raiz do microSD para criar `/sd/apps/NArchipel`.

O padrão deste jogo é o APP1, e é ele que a Loja (3.5.1, Hub 0.15.18) e o microSD recebem. O perfil **ES5 ainda não aceita o jogo**.
Em 2026-12-31 o acorde de toque `move_forward+jump` passou a valer também no ES5
(`build2d.py` e `input2d.js`), e por isso o `--check` ES5 agora corre até o fim
e lista o que falta (~1.000 itens):

- **animação esquelética**: as trilhas de ossos dos personagens (o maior bloco),
  `AnimationTree` e o limite de 1 a 24 ossos por esqueleto;
- **trilhas de animação em nós 3D** (`visible`, `playing`, `emitting`,
  `transparency`, `scale`, `omni_range`) nas moedas, inimigos e projétil;
- **nós só do APP1**: `CPUParticles3D`, `Label3D` (o contador de moedas),
  `GridMap` (o palco), `Decal`, `ReflectionProbe`, `CanvasLayer` e
  `TouchScreenButton`;
- **tradutor GDScript → JS**: `enum`, `as CharacterBody3D`, continuação de linha
  em `PhysicsRayQueryParameters3D.create(`, `_integrate_forces`, e os métodos
  `DisplayServer.is_touchscreen_available` e
  `RenderingServer.get_current_rendering_method` (o joystick virtual);
- **estrutura**: "A composição com Bullet requer uma única cena 3D" (o
  `bullet.tscn` com `MeshInstance3D` não vira `rigid_template` no ES5) e o
  `GlowSprite` das moedas com transparência.

O jogo vai para a S31 em APP1, pela Loja e pelo microSD.

## Truques de desempenho

Aplicados pelo pipeline da C3D a partir do `c3d.export.json` do projeto:

- **Modo compacto** (`compact_runtime`): 16 listas curtas de propriedades por nó
  em vez de uma tabela esparsa, o que encolhe a BSS da árvore de 626 nós.
- **Recursos no cartão** (`sd_assets`): malhas, texturas, animação, colisores e
  áudio ficam em `assets.bin` e `sound0.bin`, lidos na abertura. O módulo cabe
  com folga no limite de 512 KiB.
- **DEFLATE**: o modelo passa de 526.856 para 50.717 bytes e os mapas de reflexo
  de 70.656 para 12.200 bytes.
- **Setores do GridMap**: as 2.921 células viram 121 setores ordenados por
  distância; só os setores visíveis entram no orçamento de 12.000 triângulos
  (`triangle_budget`, `raster_triangles`), com alcance mínimo de 16 m.
- **JOB1**: o segundo núcleo da S31 processa parte da geometria e faixas
  alternadas do rasterizador; na escala 4 (`scale`) também amplia metade das
  linhas.
- **LOD do robô**: em cenas com GridMap grande o exportador testa uma redução de
  1% nos esqueletos de `CharacterBody3D`; aqui o robô do jogador ficou com
  +358 triângulos porque ainda coube terreno no orçamento.
- **Instâncias de moedas**: as 73 moedas compartilham duas malhas e giram com
  posição, orientação e tempo de animação próprios; projéteis reciclam a
  instância mais antiga (`instances`, `recycle`).
- **Física**: Bullet a 120 Hz com até 8 passos por quadro e 1.360 KiB
  (`bullet_kib`); as 2.988 formas de colisão viram 1.058; os oito sensores dos
  inimigos e as três consultas da câmera usam o caminho direto do Bullet.
- **Contador**: as cinco camadas de `Label3D` ficam em billboard de tamanho fixo
  com contorno, para ler o número de qualquer ângulo.

## Medição na S31

Medido na Guition S31 (CelerOS 1.22.0, API 70) com `celerctl top` e as janelas
de três segundos do `C3D_PROFILE` no `kern.log`, na ilha inicial:

| | APP1 |
| --- | ---: |
| Quadros por segundo | 6–10 FPS |
| Tempo por quadro | 95 ms |
| Desenho 3D (`draw`) | 61 ms |
| Outros (`other`) | 30 ms |
| Física (`solver`) | 2,2 ms |
| Present | 0,3–0,6 ms |

Andar pelo joystick, pular e atirar rodaram sem erro no `kern.log`. Como no
PinPal, o limite é o rasterizador por software: `main` em 95 % e `clrn-video`
em 40 %, com 2.671 de 3.850 triângulos visíveis.

## Licença

MIT do godot-demo-projects, com atribuição a "Godot Engine contributors" e à
revisão de origem. Veja [LICENSE.md](LICENSE.md).
