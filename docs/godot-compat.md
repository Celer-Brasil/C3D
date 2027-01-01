# Vinte melhorias de compatibilidade entre o Godot e a C3D

A Guition S31 entra no fluxo do Godot como mais um destino. O mesmo projeto, o mesmo InputMap e o mesmo `c3d.export.json` geram Linux, Windows, Android e o ZIP do CelerOS. O que a placa não tem em aceleração 3D, a exportação compensa sozinha: resolução adaptativa, pintura rápida, mipmaps, XespV no hart 1 e os dois núcleos quando o firmware oferece `forkFrame`. Nada disso pede uma opção do projeto. O [relatório](#diagnóstico-em-um-comando) lista o que foi aplicado e o que ficou para trás.

As melhorias foram verificadas no computador com Godot 4.8, [três testes novos](#testes) e a compilação do módulo da S31 pela cadeia RISC-V. Nenhuma melhoria foi medida na placa nesta rodada. O que depende de hardware tem autoteste em tempo de execução e volta ao caminho escalar quando a conferência falha.

## As vinte melhorias

| # | Melhoria | Onde aparece |
| --- | --- | --- |
| 1 | Node repetido sem as threads de fundo quando o V8 cai ou trava | `noderun.py`, toda a linha de comando e o plugin |
| 2 | Avisos de perda na S31 junto do resultado, no editor e na CLI | **C3D - Verificar compatibilidade**, `exporter.warnings` |
| 3 | `--report JSON` com erros, avisos, perdas, otimizações e medições | `export.py --report` |
| 4 | Erros de limite nomeiam os culpados | `caminho.glb (1 204 tris), ...` |
| 5 | `--check` compila o módulo da S31 e confere o tamanho da imagem | `build.compile_renderer` |
| 6 | `--all` com uma linha por destino | `C3D ALL: celeros OK  linux OK  ...` |
| 7 | Porta da única S31 ao alcance preenchida no diálogo de instalação | `plugin.gd`, `Exporter.detect_devices()` |
| 8 | Cor de fundo do projeto quando não há WorldEnvironment | `default_clear_color` |
| 9 | Enquadramento pela proporção da janela do projeto, inclusive vertical | `camera.viewport` |
| 10 | InputMap vira barramento de entrada na S31 sem alterar o projeto | `bus` em `models.js`, permissão `input` |
| 11 | Teclado HID e gamepad lidos pelo runtime 3D | `main.js`, `Input.poll()` e `Input.padState()` |
| 12 | Áudio curto tocado depois do quadro, sem atrasar a simulação | `main.js` |
| 13 | Efeitos de áudio de até 250 ms no perfil 2D ES5 | `sfxN.wav`, `System.playWav` |
| 14 | Panel e ProgressBar no perfil 2D ES5, com o tema padrão do Godot: alfa por `System.setAlpha`, botões por estado, slider, CheckBox, CheckButton e separadores | `tree2d.js`, `draw2d.js`, [godot-ui.md](godot-ui.md#controles-padrões-sem-theme) |
| 15 | Resolução adaptativa 2× → 4×, 6× ou 8× pelo custo medido | `c3d.export.json` → `"adaptive"` |
| 16 | XespV também na ampliação 4× | [rgb565.inc](../core/rgb565.inc) |
| 17 | Pintura rápida automática, com recuo quando a imagem passa do limite | `C3D_FAST_PAINT` |
| 18 | Sprite2D com `hframes`/`vframes`, `region` e `offset` no perfil 2D ES5 | `scene2d.gd` |
| 19 | `--doctor` e `--devices` | `export.py` |
| 20 | `--all` grava um relatório por destino e a prévia mostra a cor do projeto | `--report` com `--all`, `preview.png` |

## Diagnóstico em um comando

```sh
.venv/bin/python platforms/godot/export.py --doctor
.venv/bin/python platforms/godot/export.py --devices
.venv/bin/python platforms/godot/export.py caminho/do/jogo --check --report build/check.json
.venv/bin/python platforms/godot/export.py caminho/do/jogo --all build/jogo --report build/jogo.json
```

`--doctor` confere sete ferramentas: Godot 4, Node 18 ou mais novo, Pillow, o SDK do CelerOS, a cadeia RISC-V do ESP-IDF, o `celerctl` e o compilador C++. Cada linha ausente traz a instalação correspondente. Desde a terceira rodada ele também confere, em um grupo à parte, o que `--android` e `--all` pedem: JDK 17 ou mais novo, o SDK do Android com Platform-Tools, Build-Tools e Platforms, o keystore de depuração e os modelos de exportação do Godot para a versão do editor. Esse grupo só informa: os demais destinos não dependem dele. Desde a quarta rodada há um terceiro grupo, só para o `--native-app`: o GDNC, que precisa ser da mesma versão do editor. `--devices` lista as S31 ao alcance do `celerctl`, por USB ou IP pareado, sem instalar nada.

O JSON do relatório reúne `runtime`, `errors`, `warnings` (o que a S31 ignora), `auto` (o que a exportação aplicou sozinha), `adaptive`, `stats`, `image_bytes` e `image_limit_bytes`. Com `--all`, o destino CelerOS grava `<nome>-celeros.json` ao lado do relatório geral. No editor, **C3D - Verificar compatibilidade** mostra o título `N perdas na S31` e as mesmas linhas. Uma perda não impede exportar: o nó continua no PC e no Android.

Um limite estourado agora diz quem estourou. Em vez de `triângulos: 9 000 > 8 000`, o erro lista `Farol.glb (3 100 tris), Caixa (2 048 tris), ...`. `--check` vai além da contagem: com o SDK e a cadeia instalados, compila o módulo da S31 e compara a imagem com o limite do carregador. Se a pintura rápida levar a imagem além do limite, o exportador recompila sem ela e avisa.

## Resolução adaptativa

A S31 rasteriza 3D em software. Para câmera livre, a C3D mede o custo de cada quadro e sobe a escala de 2× até o limite escolhido. Quando o quadro volta a caber no orçamento, a resolução retorna ao valor anterior. O padrão é `max_scale` 6, `budget_ms` 18 e `recover_ms` 15,5. Ajuste ou desative em `c3d.export.json`:

```json
{ "version": 1, "adaptive": { "max_scale": 4, "budget_ms": 20, "recover_ms": 16 } }
```

```json
{ "version": 1, "adaptive": false }
```

`max_scale` aceita 4, 6 ou 8. `recover_ms` precisa ser menor que `budget_ms`. A prévia no PC mantém a escala 2×, porque o computador não reproduz o custo da placa. A escala adaptativa só vale para a área inteira em câmera livre. Em câmera fixa o quadro conserva a escala do projeto, como antes.

## O que a S31 faz sozinha

O relatório `auto` descreve o que a exportação decidiu para a cena atual:

- **Resolução adaptativa** nas cenas de câmera livre (veja acima).
- **Mipmaps por triângulo** em texturas minificadas, para evitar o cintilação de texturas distantes.
- **Saída RGB565 por XespV no hart 1 nas escalas 2× e 4×**, com autoteste e fallback escalar.
- **Geometria e pintura nos dois núcleos** quando o firmware oferece `forkFrame`.
- **Luz difusa de malhas paradas reutilizada** enquanto a câmera orbita.
- **Faixas vazias aparadas por triângulo** (`C3D_FAST_PAINT`), com recuo automático pelo tamanho da imagem.
- **Pacote de modelos comprimido com LZ4** quando `models.bin` passa de 256 KiB, para caber na cota de assets do CelerOS.

Para comparar com o caminho sem otimização, defina `C3D_APP_FAST_PAINT=0` ou `C3D_NO_SIMD` no ambiente da exportação.

## Entrada sem código por plataforma

As ações do InputMap continuam iguais no Godot. Na exportação para a S31, o exportador lê os eventos de cada ação e monta o barramento de entrada:

| Evento no InputMap | Na S31 |
| --- | --- |
| Tecla (A, D, W, S, E, Espaço, Enter, setas) | código HID do teclado |
| `JoypadButton` A ou X, clique esquerdo | `accept` |
| `JoypadButton` direcional | `left`, `right`, `up`, `down` |
| `JoypadMotion` nos eixos 0 e 1 | alavanca analógica com zona morta |

O manifesto do app recebe a permissão `input`. Em tempo de execução, `main.js` consulta `Input.poll()` e `Input.padState()` depois de cada atualização de câmera e de controle, normaliza as diagonais e gera `tap` quando a cena aceita toque. O projeto não muda: no PC e no Android as mesmas ações respondem pelo runtime do Godot.

## Cor de fundo e enquadramento

Sem `WorldEnvironment`, a S31 usa `rendering/environment/defaults/default_clear_color` do projeto. A cor do céu do editor passa a ser a cor do primeiro quadro e da prévia. A câmera leva a proporção da janela (`display/window/size/viewport_width/height`, padrão 1152 × 648) para manter o enquadramento do Godot em projetos verticais. Antes, um projeto vertical era esticado para a tela de 1024 × 600.

## Node estável

O Node 24.24.0 de algumas máquinas derruba o processo com SIGSEGV ou deixa de responder nas threads de segundo plano do V8, no lint e na prévia. A medição de 30 execuções do `lint.js` do CelerOS, uma por conjunto de flags, mostrou que tirar o JIT não basta: sem flags o Node concluiu 10 (19 quedas e 1 trava), com `--jitless` concluiu 17 (8 e 5) e com `--v8-pool-size=0` concluiu 1. As threads de análise, de compilação e de coleta continuam. Sem nenhuma thread de fundo, `--single-threaded`, concluiu as 30.

Por isso o pipeline tenta até três vezes: normal, `--single-threaded` e `--single-threaded --jitless`. Só repete quando o Node termina por sinal ou deixa de responder em 30 s, dobra a espera a cada tentativa e nunca repete um erro de script. Depois da primeira queda, todas as outras chamadas Node do mesmo processo já começam por `--single-threaded`: o defeito é do executável, não do script. A saída mostra `C3D: este Node cai nas threads de fundo do V8; as chamadas seguintes comecam com --single-threaded.` e, a cada queda, `C3D: Node encerrou (sinal 11). Repetindo com --single-threaded.` Em uma máquina com esse defeito, rode os scripts Node avulsos com `node --single-threaded` ou aponte um executável são com `C3D_NODE`. A CI usa Node 22.

## Perfil 2D ES5

O perfil 2D sem módulo nativo ganhou o que os jogos de interface mais pedem:

- **Panel e ProgressBar**, com as cores do `StyleBoxFlat` de fundo e de preenchimento e a porcentagem opcional do ProgressBar.
- **Sprite2D com `hframes`/`vframes` e `frame`**, `region_enabled` com recorte da folha e `offset`. Um `Sprite2D` de folha 64 × 16 com `hframes = 4` exporta os quatro quadros como imagens separadas. A exportação acusa quadro fora da faixa ou folha não divisível.
- **Efeitos de áudio curtos**: cada `AudioStreamPlayer` com PCM de 16 bits entre 8 e 48 kHz, até 250 ms, sem loop, pitch 1 e barramento 0 vira um `sfxN.wav` tocado por `System.playWav` depois do desenho. O Godot 4.8 importa WAV em QOA por padrão; a exportação decodifica com `AudioStreamWAV.load_from_file`. Os demais reprodutores continuam mudos e o build diz quais e por quê: `C3D AVISO: main/Blip: pitch ou barramento. O nó fica mudo no perfil 2D ES5 da S31.`

## XespV na ampliação 4×

O hart 1 da S31 tem instruções de vetor de 128 bits. O hart 0 não tem, e a região de LP RAM não é acessível a elas. A C3D só usa XespV depois de um autoteste em tempo de execução que compara os pixels com a conversão escalar e confere o núcleo, a região de memória e o alinhamento de 16 bytes.

A ampliação 2× já convertia oito pixels em duas linhas de dezesseis. Agora a **4×** executa a mesma conversão duas vezes para ter as cópias que os dois `vzip` finais precisam e escreve quatro linhas de trinta e dois pixels por bloco. As instruções são as mesmas já validadas na placa: `vld.128.ip`, `vunzip.16`, `vunzip.8`, `vzip.8`, `vzip.16` e `vst.128.ip`. O autoteste cobre cada escala uma vez por módulo. As escalas 6× e 8× continuam escalares: a 6× não é potência de dois e a 8× precisa de mais registradores do que a unidade tem.

A cadeia do ESP-IDF não emite `esp.*` por conta própria: o autovetorizador do GCC mira RVV, ausente no S31. Todo o caminho SIMD é assembly explícito, restrito a formas de instrução que já rodam no firmware.

A referência das instruções, com `vzip` e `vunzip` na forma de três operandos (`qz, qx, qy`) e o pós-incremento de `vld.128.ip`, está em [esp-dl](https://github.com/espressif/esp-dl/blob/master/tools/agents/skills/esp32p4-pie-simd/references/instructions.md). A forma de dois operandos equivale a `qz = qx`.

## O que ficou de fora

- **Escala 2× por PPA.** O contrato de vídeo do CLRN oferece FILL, COPY e SCALE2, todos bloqueantes e só de scratch para o painel. O PPA não foi mais rápido que a ampliação nativa na [medição do guia](guide.pt-BR.md#aceleração-na-guition-s31), portanto não é ativado.
- **DMA2D além da cópia.** Blend, rotação, CLUT e JPEG não existem no contrato atual. Uma extensão do firmware do CelerOS abriria esses caminhos.
- **Perfil APP1 (GDNC).** O compilador GDNC não está instalado neste ambiente. Nenhuma das melhorias toca o caminho AOT; o perfil continua como estava.
- **Adaptativa no 2D ES5.** A projeção da sobreposição assume escala 2×. O perfil 2D mantém a resolução do projeto.
- **Medições na placa.** O autoteste do XespV 4× roda na primeira chamada do hart 1 e volta ao escalar se os pixels divergirem. Um ensaio de desempenho na S31 ainda não foi feito.

## Segunda rodada: paridade

A segunda rodada partiu do que o `--check` recusava nos projetos do repositório. Três fixtures (NinePatch, TextureRect e TextureProgressBar) nem passavam pela tradução do GDScript no perfil ES5, e o relatório gravava `errors: []` nesses casos. Tudo abaixo vale para o perfil 2D ES5 e foi conferido pelo teste [parity2d](#testes).

### Relatório completo

Os erros do perfil 2D e os limites do 3D agora entram em `errors` do `--report`, junto com os avisos do Python: reprodutores de áudio que ficam mudos e propriedades resolvidas na exportação. O exportador junta as listas do Godot e do Python em vez de substituí-las, e a primeira gravação de cada exportação descarta o relatório da execução anterior.

### GDScript no perfil ES5

| Área | Agora aceita |
| --- | --- |
| Saída | `print` e `print_rich` com todos os argumentos, convertidos como `str()` |
| Números | `/` entre inteiros dá a divisão inteira e `%` só existe entre inteiros, como no Godot; `match` aceita vários padrões por ramo; um literal em várias linhas é uma declaração só (quarta rodada) |
| Matemática | `floor`, `ceil`, `round`, `pow`, `fmod`, `wrapf`, `rad_to_deg`, `tan`, `atan`, `exp`, `log`, `lerp`, `lerpf`, `remap`, `smoothstep`, `snapped`, `is_equal_approx`, `is_zero_approx`, `randf_range`, `randi`, `randomize`, `range` com um a três argumentos e `char` |
| String | `substr`, `begins_with`, `ends_with`, `contains`, `replace`, `count`, `find`, `rfind`, `to_int`, `to_float`, `pad_zeros`, `repeat`, `trim_prefix`, `trim_suffix`, `join` e `format` com `{}`, `{0}`, `{nome}`, `{:08.3f}`, `{:>4}`, `{:x}` e `{{` |
| Dictionary | `for k in dict`, `values`, `size`, `erase`, `clear`, `duplicate(true)`, `is_empty`, também dentro de corrotinas |
| Lambda | Zero ou mais argumentos, com corpo de uma expressão ou de instruções (`func(): contagem += 1`), na mesma linha ou no bloco indentado seguinte; as variáveis locais da função que a criou entram por valor a cada chamada, como no Godot |
| Singleton | `Engine.get_physics_steps_per_second`, `Engine.get_time_scale`, `Engine.is_editor_hint`, `Time.get_ticks_msec`, `Time.get_ticks_usec`, `OS.has_feature("celeros")` |
| Constantes | `Classe.CONSTANTE` de `TextureRect`, `TextureButton`, `TextureProgressBar`, `Control`, `Label`, `Node`, `Timer`, `Tween`, `Animation`, `Camera2D` e outras; `SIDE_*`, `CORNER_*`, alinhamentos e `TYPE_*`; `Color.RED` e demais cores nomeadas |
| Callable | `_metodo`, `self._metodo` e `objeto.metodo` como valor: `botao.connect("pressed", _ao_clicar)` e `tween_callback(_fim)` amarram o objeto; `disconnect` e `is_connected` reconhecem a mesma referência |
| Nós | `set_process`, `set_physics_process`, `is_processing`, `is_physics_processing`, `find_child("B*x")`, `set_meta`, `get_meta`, `has_meta`, `remove_meta`, `create_tween` |
| Construtores | `Label.new()`, `Button.new()`, `TextureRect.new()`, `Panel.new()`, `ProgressBar.new()`, `Sprite2D.new()` e os demais nós de interface, com os padrões do Godot |

As funções de `String` e de `Dictionary` e a matemática vivem no emissor compartilhado [rules.py](../platforms/godot/rules.py), portanto valem também para os módulos compilados com `compile_resource`.

### Tween

O perfil ES5 ganhou o `Tween` do Godot 4: `tween_property`, `tween_interval`, `tween_callback`, `tween_method`, `set_trans`, `set_ease`, `set_parallel`, `parallel`, `chain`, `set_loops`, `set_delay`, `set_speed_scale`, `set_process_mode`, `set_pause_mode`, `bind_node`, `kill`, `stop`, `pause`, `play`, `is_running`, `is_valid`, `get_total_elapsed_time`, `get_loops_left` e `custom_step`, com os sinais `finished`, `loop_finished` e `step_finished`. `await tween.finished` funciona.

As curvas são as equações de Robert Penner que o Godot usa, com `EASE_OUT`, `EASE_IN_OUT` e `EASE_OUT_IN` derivadas da função de entrada. O calendário é o do `SceneTree`: os Tweens avançam depois dos callbacks de processo, então o `_process` do quadro *f* vê *f* − 1 passos. Cada repetição devolve a propriedade ao valor inicial da primeira volta. `"position:x"` anima um componente e passa pelo setter do nó, de modo que a interface recalcula o layout.

### Nós 2D

- **ProgressBar e TextureProgressBar** seguem as regras de `Range`: passo, limites, redesenho no modo retido e `value_changed`.
- **Sprite2D** com `hframes`/`vframes` redesenha quando `frame` muda em execução.
- **TextureRect** resolve `stretch_mode` e `flip_h`/`flip_v` no atlas, no tamanho que o Godot deu ao controle: `STRETCH_SCALE`, `STRETCH_TILE`, `STRETCH_KEEP`, `STRETCH_KEEP_CENTERED`, `STRETCH_KEEP_ASPECT`, `STRETCH_KEEP_ASPECT_CENTERED` e `STRETCH_KEEP_ASPECT_COVERED`. `set_stretch_mode`, `set_flip_h`, `set_flip_v` e `set_expand_mode` são aceitos e guardados, mas não redesenham: o relatório avisa quando o script os usa.
- **TextureProgressBar** desenha `texture_under`, `texture_progress` e `texture_over` com os tons de `tint_*`, e corta a camada de progresso pela fração nas quatro direções lineares de `fill_mode`, que pode mudar em execução. `nine_patch_stretch` e os modos radiais continuam sendo erro no perfil ES5.

### O que ficou de fora nesta rodada

- **3D CLRN**: as lacunas levantadas (sombras, alcance de luz, projeção ortogonal, trilhas de escala, física vertical, RigidBody3D nativo) dependem do módulo nativo e ficam para outra rodada.

A lambda com corpo de instruções e o `NinePatchRect` no perfil ES5, que ficaram de fora aqui, entraram na terceira rodada.

## Terceira rodada: paridade

A terceira rodada fechou o que a segunda deixou aberto (lambda com corpo, `NinePatchRect` e o GDScript do perfil 3D nativo), levou os limites da `Camera2D` ao perfil 2D ES5 e tirou do caminho dois ruídos que escondiam regressões: um oráculo que modelava um mouse que a S31 não tem e um Node que caía por conta própria em duas de cada três execuções. O `--doctor` passou a conferir também o que `--android` e `--all` pedem.

### Toque, não mouse

A S31 só informa a posição com o dedo pousado. O oráculo de botões dos testes emulava um mouse parado sobre o controle, e o runtime devolvia `is_hovered()` verdadeiro com o dedo pousado; num botão desabilitado, que nunca recebe a soltura, também depois de soltar. Um `BaseButton` sob `InputEventScreenTouch` no Godot nunca fica `is_hovered()`. O oráculo passou a emular toques e arrastos, e o runtime segue a mesma regra: `is_hovered()` é sempre falso, e o destaque interno de toque acaba com o ponteiro, em qualquer estado do botão. As 121 amostras dos oito modos do `TextureButton` (pressionar, soltar, alternar, desabilitar, `set_pressed_no_signal`, desabilitar no meio do toque e arrastar para fora) batem com as do Godot.

### NinePatchRect

A S31 não estica nem recorta em tempo real, então as nove fatias viram uma única imagem do atlas, no tamanho que o Godot deu ao controle, como já acontece com o `TextureRect`. Os cantos ficam no tamanho da textura; bordas e centro esticam (`AXIS_STRETCH_MODE_STRETCH`), repetem no tamanho natural cortando a última (`TILE`) ou repetem em vezes inteiras, escalonadas para fechar o espaço exato (`TILE_FIT`). Uma `region_rect` vazia, que é o padrão do Godot, significa a textura inteira. `draw_center = false` deixa o centro transparente, na cor da chave do atlas. Um controle menor que as margens encolhe as bordas juntas. `get_texture()` continua devolvendo a textura original; `set_patch_margin`, `set_h_axis_stretch_mode` e `set_region_rect` são aceitos e guardados, mas não redesenham, e o aviso do relatório diz o porquê.

### Lambda com corpo, Callable guardada e Array

Uma lambda com corpo de instruções, `func(): contagem += 1` na mesma linha ou com o corpo indentado nas linhas seguintes, inclusive dentro de `connect(...)`, `tween_callback(...)` ou de um laço, passa pelo mesmo tradutor dos métodos: `if`, `for`, `return` e `await` valem dentro dela. A semântica é a do Godot 4.8, conferida no editor headless: a variável local capturada entra **por valor a cada chamada** e a da função que a criou não muda; um array ou dicionário capturado é o mesmo objeto; `self.campo` continua ao vivo.

```gdscript
var base := 10
var cb := func():
	base += 1
	registro.append(base)
cb.call()
cb.call()                                  # registro: [11, 11]; base continua 10
for item in [1, 2, 3]:
	var depois := func(): mostrar.append(item)
	depois.call()                           # mostrar: [1, 2, 3]
var dobro := [1, 2, 3].map(func(x): return x * 2)   # [2, 4, 6]
```

`cb.call(argumentos)` chama uma Callable guardada em variável, membro ou atributo. `Array.map` e `Array.reduce` aceitam lambdas e métodos. `Object.call("metodo")`, a chamada dinâmica por nome, continua sem suporte no perfil ES5.

### Camera2D com limites

`limit_left`, `limit_top`, `limit_right` e `limit_bottom` passam a valer no perfil 2D ES5, com a regra medida no Godot 4.8 em 1 152 casos e conferida quadro a quadro. Por eixo, o corte recai sobre o canto da tela dado pela posição global da câmera: em `ANCHOR_MODE_DRAG_CENTER` esse canto é a posição menos metade da tela; em `ANCHOR_MODE_FIXED_TOP_LEFT` é a própria posição, sem descontar o tamanho da tela. Uma região maior que a tela prende a câmera nas bordas. Uma região igual ou menor **centra** a tela nela, e limites invertidos também centram. O `offset` da câmera entra depois do corte e não é limitado; `limit_enabled = false` desliga tudo. `limit_smoothed` só tem efeito com suavização de posição, que continua fora do perfil, então é aceito sem efeito. O extrator só grava os limites que saem do padrão de ±10 000 000.

Pelo script, `set_limit_*`, `get_limit_*`, `limit_left = 100`, `limit_enabled`, `set_offset`, `get_offset` e `anchor_mode` funcionam, com redesenho em modo retido. Os getters devolvem os padrões do Godot quando o nó não define o limite.

Uma diferença de fase continua: o runtime desenha a posição movida no mesmo quadro. No Godot isso depende da ordem na árvore. Com a câmera num ramo posterior ao script que a move, como um `Player` que carrega a própria câmera, o desenho segue o mesmo quadro; num ramo anterior, só no quadro seguinte. Zoom, suavização de posição, rotação e arrasto automático (`drag_horizontal_enabled`, `drag_vertical_enabled`) param a exportação com um erro que nomeia a propriedade.

### GDScript no perfil 3D nativo

O tradutor de GDScript para C++ do perfil CLRN passou a aceitar o que os scripts 3D mais usam, com os valores conferidos no Godot 4.8 headless:

- **Enums**: nomeados ou anônimos, em várias linhas, com vírgula final e valor explícito (`enum Estado {PARADO, ANDANDO, CORRENDO = 5, PULANDO}`). Um enum nomeado vira tipo em `var`, `@export`, parâmetro e retorno; só `Estado.PULANDO` é válido, como no Godot 4.8 — o nome solto não existe.
- **Constantes de classe**: `const` podem referenciar outras constantes, enums e globais em qualquer ordem, como no Godot.
- **Globais**: 305 constantes (`KEY_*`, `MOUSE_BUTTON_*`, `JOY_*`, `TYPE_*`, `OK`, `ERR_*`) e 174 membros de 27 classes (`Vector3.AXIS_X`, `Node.PROCESS_MODE_*`, `Tween.TRANS_*`, `Object.CONNECT_ONE_SHOT`).
- **`match`**: literais, constantes, enums, globais e expressões simples, vários padrões por ramo e `_` no fim. O sujeito é avaliado uma vez. Padrões com `var`, arrays e dicionários continuam rejeitados.
- **`in` e `not in`** em lista literal, exigindo o mesmo tipo dos dois lados: o Godot dá `1 in [1.0] == false`, e o C++ compararia de outro jeito, então tipos mistos são rejeitados.
- **Funções**: `absi`, `absf`, `sqrt`, `floor`, `ceil`, `round`, `floori`, `ceili`, `roundi`, `sign`, `deg_to_rad`, `rad_to_deg`, `lerp`, `clamp`, `min`, `max`, `int()`, `float()`, `is_zero_approx`, `is_equal_approx`. Um método do script com o mesmo nome vence a função global, como no Godot.
- **Sintaxe**: `class_name`, `@tool`, `@icon`, `@export_group`, `@export_enum`, docstrings, o prefixo `self.` e `#` dentro de strings (`"Cesta #1"`).

Continuam fora, por depender de runtime ou do link: `%NoUnico`, `set`/`get`, `await`, `super()`, `is`/`as`, strings com `%` e `format()`, arrays e dicionários tipados, e a divisão, o módulo e as funções transcendentais, que exigiriam `__divdi3` e a libm que o CLRN não linka.

### O que ficou de fora nesta rodada

- **Nada foi medido na placa.** O `NinePatchRect`, os limites da câmera e as lambdas de corpo foram conferidos no Godot headless e no app rodando no Node, não na tela da S31.
- **Fase da câmera**: descrita acima; só difere do Godot quando a câmera está num ramo anterior ao script que a move.
- **`Object.call("metodo")`**, a chamada dinâmica por nome, continua sem suporte no perfil ES5.
- **Tradutor 3D**: a lista acima.

## Quarta rodada: o que quebra os jogos

A quarta rodada partiu do que as medições na placa mostraram nos jogos de interface: um GDScript que divide e conta diferente do Godot, um perfil ES5 que redesenha a tela inteira a cada sprite que se move e um APP1 que encerra sem dizer por quê. Tudo abaixo foi conferido contra o Godot 4.8 headless e no app rodando no Node, salvo onde se diz o contrário.

### Divisão inteira no perfil ES5

No Godot 4.8, `int / int` dá a divisão inteira, truncada em direção ao zero: `5 / 2` é `2` e `-7 / 2` é `-3`. Basta um `float` num dos lados para o resultado ser real: `9 / 2.0` é `4.5`. E `%` só existe entre inteiros; `7 % 2.0` nem compila. O perfil ES5 traduzia `/` para a divisão do JavaScript, sempre real, e o `%` para o resto do JavaScript, que aceita qualquer número. Um cronômetro que divide os segundos por 60 ou um índice que divide pela contagem de colunas saía com casas decimais.

O tradutor decide pelo tipo que enxerga: `var n: int`, `var n := 7`, um parâmetro tipado, a variável de `for k in 5` ou de `for i in range(n)`, `len`, `size`, `int`, `floori`, `randi` e as outras funções de resultado inteiro, e o membro declarado como inteiro (`var colunas: int = 3` ou `var colunas = 3`). Entre dois inteiros, `/` trunca e `%` dá o resto, com o sinal do dividendo como no Godot (`-7 % 3` é `-1`); `/=` e `%=` seguem a mesma regra. Com um `float` num lado, `/` segue real e `%` para a exportação com um erro que cita a expressão. Quando os dois lados são de tipo desconhecido, como um parâmetro de lambda sem tipo, a divisão decide em tempo de execução pelo valor.

```gdscript
var colunas: int = 3
var total := 0
for k in 5:
	total += k / 2                     # 4, e não 5.0
trace.append([5 / 2, -7 / 2, 9 / 2.0, 9 / colunas, total])   # [2, -3, 4.5, 3, 4]
var q := 5
q /= 2                                # 2
```

Um limite permanece: o JavaScript não distingue `9.0` de `9`. Uma divisão entre valores sem tipo declarado, `9 / n` com `n` recebido como `2.0`, dá `4`, onde o Godot daria `4.5`. Declarar `var n: float` resolve: aí o tradutor sabe que o resultado é real.

### `match` de vários padrões e literais em várias linhas

`match` aceita vários padrões por ramo, separados por vírgula, e constantes no padrão:

```gdscript
const SALA := 7
match chave:
	1, 2:
		return "baixo"
	SALA, 9:
		return "sala"
	_:
		return "outro"
```

Um literal de array ou de dicionário aberto em várias linhas, em `const`, `var` ou `@onready var`, passa a ser uma declaração só; antes cada linha virava uma instrução e a tradução parava num erro de sintaxe. Padrões com `var`, arrays e dicionários continuam fora do perfil ES5, como no tradutor 3D.

### ProgressBar na S31

A placa mostrou uma `ProgressBar` do perfil ES5 sem preenchimento, e fora dela o defeito não aparecia: na prévia e no app rodando no Node a barra pinta. A diferença está no firmware. O tema padrão do Godot 4.8 pinta o fundo da barra com `#1a1a1a` a 30% e o preenchimento com branco a 40% (medido no editor), e o runtime ES5 passava os dois pelo `System.setAlpha`, como faz com painéis e botões. No desenho direto no painel, o CelerOS faz essa mistura com `Panel::effect`, que lê cada linha com `readRect`, mistura e reescreve; no painel da S31, `Panel_Device::readRect` é vazio, então a linha misturada é memória sem conteúdo. A prévia lê os pixels de verdade e por isso não reproduz.

No Godot o preenchimento sempre cobre o fundo da própria barra, então a cor achatada dele é exata: branco a 40% sobre fundo a 30% sobre o que fica atrás, tudo calculado na exportação. O preenchimento passou a entrar opaco, sem `setAlpha`; o fundo da barra, os painéis e os botões seguem com o alfa. No tema padrão sobre o painel de 60% da fixture [default_ui](../tests/fixtures/default_ui), o preenchimento dá `(126, 126, 126)` e a prévia confere com a captura do Godot. Uma barra com preenchimento semitransparente sobre uma imagem perde a mistura real com a imagem, que a S31 não fazia de qualquer jeito.

### Desenho parcial sem física 2D

Sem `physics2d` o perfil ES5 fica no modo retido: em repouso nada se pinta e só o que mudou é repintado. Mas um `Sprite2D` ou um `TileMapLayer` movido por script refazia o layout e redesenhava a tela inteira, que é o caso dos jogos sem física com algo se movendo; nas medições na placa, 10 a 16 FPS. Agora esses nós, quando não têm filhos desenháveis, repintam só o retângulo antigo e o novo, com a pose recalculada pela mesma aritmética do desenho completo (ancestrais girados, deslocamento de câmera). Passam pelo mesmo caminho as duas formas de mover: `position = Vector2(...)`, que o setter vigia, e `position.x += ...`, `position.y = ...`, que o tradutor anuncia ao runtime depois da escrita.

Na cena sintética de 320 × 180 ampliada 3× (fundo, vinte sprites, dois em movimento, Label, Button e Panel), ao longo de 130 quadros com três fases de movimento, o retido pintava 51,7% do desenho integral e pinta 1,3%. Um sprite andando custa 11 808 pixels por quadro contra 1 273 764 do integral, dois sprites distantes 21 024 em duas regiões, e o repouso continua em zero. Com um `TileMapLayer` retido, 112 320 contra 1 310 628. Os pixels são os do desenho integral quadro a quadro nas três telas sintéticas: integral, `copySprite` com recorte e `setClip`/`pushSprite`.

Um nó alterado durante um layout pendente que não muda o desenho também deixou de forçar a tela inteira: a soltura de um botão cujo `pressed` regenera um tabuleiro igual segue por região. No Campo Minado, essa soltura passou de 1 345 556 pixels para 25 984, e os 47 quadros do roteiro continuam idênticos pelo caminho retido e pelo integral.

Continuam no desenho integral: `position.x` de um sprite com filho desenhável, qualquer mudança de `Camera2D`, `TextureButton` movendo (é alvo de toque), `offset`, `centered`, `visible` e `image` mudando, Label ou Button em fonte do atlas no caminho do sprite, e tudo com `physics2d`.

### APP1: matemática do 2D, `load()` e o hover sob toque

O perfil APP1 2D não liga a libm: a cadeia da S31 compila com `-nostdlib`, e as funções transcendentais só existiam no 3D, por `dynamics/port.cpp`. Por isso `maxf`, `minf`, `clampf`, `absf`, `sqrt`, `sin`, `cos`, `atan2`, `pow`, `lerpf`, `deg_to_rad` e as demais faltavam no 2D, e o `--check` recusava o script. Agora [math.h](../platforms/godot/aot/math.h) traz rotinas próprias, as mesmas séries de seno, cosseno e arcotangente do 3D e exponencial, logaritmo e potência por bits e polinômios, ligadas ao código só quando algum método é usado: cerca de 6 KB de imagem no pior caso. São 52 funções, as de escalar e as de `Vector2` (`length`, `distance_to`, `direction_to`, `dot`, `cross`, `angle_to`, `rotated`, `move_toward`, `lerp_angle`...), e as 72 amostras do teste batem com o Godot 4.8 com desvio máximo de 1 ULP. `abs`, `sign`, `floor`, `round` e `snapped` preservam `int` como no Godot. `length`, `min` e `lerp` também são métodos de `String`, `Array` e `Color`; esses três receptores entraram na quinta rodada.

`load()` em runtime não tem de onde carregar no APP1 e devolvia a própria string; atribuída a um `stream`, encerrava o app com `fail(104)`, sem dizer por quê. Agora um literal de recurso que a cena já referencia dobra como o `preload` (som, cena, textura), e qualquer outro caso, caminho variável ou recurso fora do pacote, para a exportação com a instrução: `load() só aceita caminho literal de um recurso que a cena já referencia; use preload ou o stream da cena`. Vale para o 2D e para o 3D.

No APP1 os botões sob toque passaram a seguir a regra medida na terceira rodada para o ES5: sem mouse nunca há hover, e o destaque interno acaba com o dedo em qualquer estado do botão. Antes `is_hovered()` era verdadeiro com o dedo pousado e depois de solto, e `get_draw_mode()` voltava a 2 após a soltura. O oráculo de botões voltou a bater: 121 amostras em oito modos.

### O GDNC no `--doctor`

O `--doctor` confere também o GDNC, que só o `--native-app` (APP1) pede. Procura em `--gdnc`, na variável `GDNC`, no `PATH` e na pasta do instalador (`~/.local/share/godot/gdnc/*/toolchain/gdnc`), roda o `--version` e só marca como pronto o GDNC da mesma versão do editor, porque o bytecode muda de uma versão do Godot para a outra. O grupo tem a linha `C3D DOCTOR: APP1 (--native-app): 0/1 item pronto` e não interfere nos outros destinos.

### O que ficou de fora nesta rodada

- **Nada foi medido na placa.** O desenho parcial, o ProgressBar, a matemática do APP1 e o hover foram conferidos no Godot headless, no Node e no C++ do PC.
- **Jogo com física 2D e HUD.** Com `physics2d`, o parcial existente se desliga ao encontrar um controle no primeiro quadro e redesenha a tela inteira a cada quadro, sem o repouso do modo retido. O extrator também grava `physics2d` para qualquer `TileMapLayer`, mesmo sem física.
- **Um `float` sem tipo declarado** no ES5 vale pelo valor: `9 / n` com `n = 2.0` dá `4` (descrito acima).
- **APP1**: `randi()`, `randomize()`, `INF`, `NAN` e `Vector2i` como emissor ficaram para a quinta rodada, que os fechou.

## Quinta rodada: o GDScript do dia a dia no APP1

O APP1, com o GDScript compilado pelo GDNC em C++ nativo, é o padrão dos jogos Godot na S31 desde 2026-12-31, e o perfil ES5 passou a ser alternativa. Esta rodada foi toda para o pipeline do APP1. Começou com uma sonda de 130 construções que um jogo usa (`tests/fixtures/gdscript_app1`): texto, arrays e dicionários, enum e constantes, `match`, `is` e `as`, singletons, chamadas dinâmicas, laços, sinais, `JSON`. O mesmo script roda no Godot 4.8 headless e no C++ gerado, e cada linha sai por `str()`. Na primeira execução a exportação parava na primeira recusa; ao todo eram 50. Agora as 144 linhas coincidem com o Godot, com as diferenças de plataforma anotadas abaixo.

### Todas as recusas de uma vez

O emissor registra cada recusa por função e por linha e segue até o fim; o gerador reúne tudo num relatório só, antes de produzir qualquer C++. Antes cada `--check` mostrava um erro e o próximo só aparecia depois de corrigir o anterior. O formato é `arquivo:Llinha função operação: motivo`, com o dicionário da operação para achar a expressão:

```
res://main.gd:L5 _ready call_builtin_type {'target': 'temp[8]:Vector3', 'type': 'Vector3', 'method': 'cross', ...}: Vector3 requer o perfil APP1 3D
res://main.gd:L10 _ready get_named {'name': 'max_fps', 'source': 'const[26]=<Engine>:Engine'}: Engine.max_fps não está disponível no APP1
```

As mensagens que antes vinham do analisador JSON do emissor (`Expecting value: line 1 column 1`) ganharam texto próprio: `Vector3 requer o perfil APP1 3D`, `Engine.<nome> não está disponível no APP1`, `Window.<nome> não está disponível no APP1 (tela inteira)`, `enum sem a chave <nome>`, `constante Array/Dictionary só aceita números, textos, booleanos, null, Vector2/Color e outros Arrays/Dicionários literais`. O que o próprio analisador do Godot recusa, como um método que não existe, continua parando antes do C3D.

### String, Array e Dictionary

Dois cabeçalhos novos, ligados à imagem só quando o projeto chama algum método deles (`WITH_TEXT`, `WITH_LISTS`), medidos contra o Godot 4.8 pelo mesmo caminho do C++ gerado no PC:

- [text.h](../platforms/godot/aot/text.h): `length`, `is_empty`, `substr`, `begins_with`, `ends_with`, `contains`, `find`, `rfind`, `count`, `replace`, `to_upper`, `to_lower`, `strip_edges`, `lstrip`, `rstrip`, `to_int`, `to_float`, `pad_zeros`, `repeat`, `reverse`, `split`, `join`, `get_slice`, `get_slice_count`, `is_valid_int`, `is_valid_float` e `format`. `find` e `rfind` dobram um `from` negativo como no 4.8; `to_int` e `to_float` repetem as peculiaridades do Godot (`"1e3"` dá 13, `"--5"` dá 5, `"inf"` dá 0.0); `format` aceita `{0}`, `{nome}`, `{_}` e `{}`. As 190 amostras do [teste](../tests/godot_aot_text.py) batem com o oráculo.
- [lists.h](../platforms/godot/aot/lists.h): `map`, `reduce`, `sort`, `sort_custom`, `find`, `rfind`, `has`, `max`, `min`, `back`, `front`, `pop_front`, `pop_at`, `insert`, `remove_at`, `fill`, `reverse`, `pick_random`, `keys`, `values`, `find_key`, `get_or_add`, `merge`, `has_all` e `erase`, com `sort` estável por inserção, `max`/`min` devolvendo nulo numa mistura de famílias e `find`/`has`/chaves comparando o tipo junto (`[2].has(2.0)` é falso), tudo como no Godot 4.8. 94 amostras no [teste](../tests/godot_aot_lists.py); o cabeçalho custa cerca de 4,7 KB de flash no 2D, medido só no tamanho da imagem.

As operações sobre contêineres que o GDScript usa sem método também entraram: `d["k"] = v` troca ou acrescenta o par (antes gravava o identificador do texto como índice e matava o app com erro 7), `x[k]` e `x.nome` com o receptor sem tipo consultam um Dictionary ou leem a propriedade, `[1] + [2]` concatena e `{a} + {b}` mescla, `for k in d` itera as chaves (passava pelos valores também), `erase` em Dictionary tira o par inteiro (antes removia só o valor), `in` e as chaves comparam o tipo junto, e `Color.lerp`. A propriedade `names: Array[String] = []` de uma cena deixa de quebrar a exportação no 2D.

`str()` passou a seguir o formato do Godot: `(1.0, 2.0)`, `(1, 2)` para `Vector2i`, `[1, 2.0, "a"]`, `{ "k": 1 }` e `{  }` vazio, `<null>`, `true`, e float sem zeros à direita e com `.0` nos inteiros (`2.5`, `150.0`, `0.0000001`, `2000000000000000000000.0`). Antes um float saía como a parte inteira, um `Vector2` como `0` e um dicionário como o identificador da lista. `%s` formata qualquer valor por esse caminho.

O operador `%` ganhou o que o Godot 4.8 tem, medido caso a caso no editor: as conversões `d`, `s`, `f`, `x`, `X`, `o`, `c` e `%%`, as flags `-` (à esquerda), `0` (zeros) e `+` (sinal), a largura e a precisão. `%5d` preenche com espaços e `%05d` com zeros; antes toda largura entrava com zeros. `%d` aceita `int` e `float` (truncado) e recusa texto e bool; `%e`, `%g`, `%b` e `%v` não existem. Um erro de formato, de tipo, de argumento faltando ou sobrando devolve o formato original e segue, como no Godot, em vez de derrubar o quadro com `fail(14)`. `typeof()` devolve os números de `Variant.Type` do Godot (`TYPE_ARRAY` é 28, `TYPE_DICTIONARY` 27, `TYPE_FLOAT` 3) em vez dos internos; por tabela `TYPE_STRING` já batia, e `match` com padrão de array (`[1, ..]`) ou de dicionário (`{"a": var x}`) depende desses números para funcionar.

### Enum, constantes, singletons e objetos

`State.IDLE` entra na imagem como a constante que é, sem dicionário em runtime; `typeof(State)`, `State.keys()` e `State.values()` constroem a lista. Uma `const` Array ou Dictionary com números, textos, booleanos, `null`, `Vector2`, `Vector2i`, `Color`, `Rect2` e outros contêineres vira uma lista no heap a cada avaliação. Singletons: `Engine.physics_ticks_per_second` lê os ticks do projeto e `Engine.time_scale` é 1.0, `Time.get_ticks_msec()` e `get_ticks_usec()` saem do relógio do app (com precisão de milissegundos), `Engine.is_editor_hint()` é falso e `OS.has_feature()` só responde verdadeiro para `"celeros"` e `"s31"`.

De `Object` e `Node`: `set(nome, valor)`, `get(nome)`, `has_method(nome)`, `call(nome, ...)`, `call_deferred(nome, ...)` e `find_child("Padr*o")` com `*` e `?`, tudo com o nome constante. `Callable.call()` serve para lambdas e para métodos amarrados, `sinal.connect(lambda)` guarda a lambda como raiz do coletor (antes só aceitava método amarrado e falhava com erro 28), `range()` serve como valor, `randomize()` semeia pelo relógio, `randi()` devolve o aleatório de 31 bits do runtime, `INF` e `NAN` são aceitos como literais e `get_window().size` é o tamanho da tela.

O primeiro tick do APP1 roda `_ready` e `_process` juntos, e o Godot esvazia a fila de adiados entre um e outro. `set_deferred` e `call_deferred` feitos em `_ready` agora valem antes do primeiro `_process`, como lá.

### JSON

[json.h](../platforms/godot/aot/json.h), ligado só quando o projeto usa `JSON`: `parse_string` lê objetos, arrays, aninhamentos, escapes e `\u` (inclusive pares substitutos) e devolve todo número como `float`, nulo em texto inválido, como no Godot; `stringify` grava chaves ordenadas por padrão, o recuo pedido, as escapes, números e `Vector2`/`Color` como texto (`"(1.0, 2.0)"`); `JSON.new().parse()` devolve o erro (0 ou 43) e `get_data()` os dados. Antes só um `{"chave": inteiro}` passava. O recorde do Snake e do Maré Alta continua igual.

### O que ficou de fora nesta rodada

- **Nada foi medido na placa.** O novo passou pelo `--check`, que compila o módulo para a S31 e roda o C++ no PC; o tamanho de `text.h`, `lists.h` e `json.h` na imagem da S31 não foi medido.
- **`Vector3` no perfil 2D** continua recusado com a mensagem clara; o valor 2D não tem a terceira coordenada.
- **Texto e precisão.** `%v` (vetores) e o flag de espaço (`% d`, que travou o Godot headless nesta medição) ficaram de fora do `%`. Cada texto continua com até 111 bytes e 512 na piscina; `str()` de um float mostra até seis casas (o Godot, em double, até 14 dígitos); `Color` guarda 8 bits por canal, então `Color(0, 0, 1).lerp(..., 0.5).b` dá 128/255; letras fora de A–Z não mudam em `to_upper`/`to_lower` e `length` conta bytes.
- **JSON**: o resultado de `stringify` é um texto da piscina (111 bytes), um dicionário com mais de 64 entradas sai sem ordenar, e `get_error_line`/`get_error_message` não existem.
- **Singletons**: `Engine` só com as duas propriedades e `Window` só com `size`; `Engine.time_scale` é sempre 1.0. `OS.has_feature` é fixo.
- **Ainda fora do APP1**: `str_to_var`/`var_to_str`, `Rect2.grow`, `Packed*Array` como receptor, `String.similarity`/`md5_*`/`sha*`, reflexão (`get_property_list`, `get_method_list`, `set_indexed`), `FileAccess` binário, `await` em laços.

## Testes

```sh
.venv/bin/python tests/godot_node.py
.venv/bin/python tests/godot_doctor.py
.venv/bin/python tests/godot_compat.py
.venv/bin/python tests/godot_compat2d.py
.venv/bin/python tests/godot_parity2d.py
.venv/bin/python tests/godot_camera2d.py
.venv/bin/python tests/godot_gdscript_parity.py
.venv/bin/python tests/godot_partial2d.py
GDNC=caminho/do/gdnc .venv/bin/python tests/godot_aot_math.py
GDNC=caminho/do/gdnc .venv/bin/python tests/godot_aot_text.py
GDNC=caminho/do/gdnc .venv/bin/python tests/godot_aot_lists.py
GDNC=caminho/do/gdnc .venv/bin/python tests/godot_aot_gdscript.py
```

- `godot_node.py` usa um Node falso que cai, trava, recusa ou nunca responde. Confere a ordem das tentativas (normal, `--single-threaded`, `--single-threaded --jitless`), a espera dobrada, a passagem direto ao modo estável depois da primeira queda, a ausência de repetição para um erro de script e o limite de tentativas.
- `godot_doctor.py` monta um diretório pessoal vazio e depois completo e confere o que o `--doctor` diz do JDK, do SDK do Android, do keystore de depuração, dos modelos de exportação e do GDNC, presente, ausente e de outra versão.
- `godot_compat.py` exporta o projeto [compat](../tests/fixtures/compat) no Godot: cor de fundo, proporção da janela, `bus` do InputMap, avisos, permissão `input`, a escala adaptativa e sua desativação, o relatório do `--check` com o módulo da S31 compilado e o pixel da prévia.
- `godot_compat2d.py` exporta o projeto [compat2d](../tests/fixtures/compat2d) com uma folha de sprites gerada e um WAV de 8 kHz. Confere os quadros, o recorte, o `offset`, Panel, ProgressBar e o `sfx0.wav`, e o aviso do reprodutor com pitch 2.
- `godot_parity2d.py` exporta o projeto [parity2d](../tests/fixtures/parity2d) e roda o app no Node por 70 quadros. Confere os valores de 60 construções de GDScript contra o Godot, o calendário do Tween nos quadros 6, 10, 30 e 60, os laços, os sinais e o `await`, os pixels do `TextureRect` esticado e invertido no atlas, as camadas da `TextureProgressBar` a 50%, o redesenho do quadro do `Sprite2D` e os pixels das duas molduras de `NinePatchRect` no atlas (esticada e ladrilhada sem centro).
- `godot_camera2d.py` exporta as dez cenas da fixture [camera2d](../tests/fixtures/camera2d): região maior, igual e menor que a tela, um eixo estreito, limites invertidos, âncora fixa, sem limites, desabilitada, com offset, com `limit_smoothed` e com arrasto automático (que dá erro). Roda cada uma no Node nos dois modos de desenho e compara o centro desenhado com o `get_screen_center_position()` do Godot a cada quadro.

- `godot_partial2d.py` exporta as três cenas da fixture [partial2d](../tests/fixtures/partial2d) no Godot e roda o app no Node sobre três telas sintéticas com framebuffer persistente: o desenho integral, o retido com `copySprite` e o retido com `setClip`/`pushSprite`. Compara os três pixel a pixel por 130 quadros e confere os pixels de cada fase do roteiro, com `position = Vector2(...)` e com `position.x += ...`. Sem Godot, testa o tradutor e os casos que caem no desenho integral.
- `godot_aot_math.py` compila com o GDNC e o g++ no PC os caminhos reais do APP1 2D e compara 72 valores com o Godot 4.8; confere também o `load()` no emissor e que um método só de `Vector2` num valor dinâmico que não é `Vector2` é pego pelo `--check`. Sem `GDNC`, pula o que depende do compilador.
- `godot_aot_text.py`, `godot_aot_lists.py` e `godot_aot_gdscript.py` seguem o mesmo caminho (GDNC, g++, oráculo no Godot headless): 190 valores de String, 94 de Array e Dictionary e as 144 linhas da fixture [gdscript_app1](../tests/fixtures/gdscript_app1), com `OS.has_feature` conferido contra a S31. `GdscriptRefusalsTest` exporta um script com sete recusas, uma por linha, e exige as sete no mesmo relatório.

- `godot_gdscript_parity.py` roda o mesmo script no Godot headless e num binário C++ compilado no host e compara os valores de enums, constantes, `match`, `in` e das funções novas do tradutor 3D. Confere também as tabelas de globais e de membros de classe contra o editor, o que pega uma mudança de versão do Godot. Sem o Godot, usa a lista fixa lida do 4.8.

No CTest, os testes se chamam `godot_node`, `godot_doctor`, `godot_compat`, `godot_compat2d`, `godot_parity2d`, `godot_camera2d`, `godot_gdscript_parity`, `godot_partial2d`, `godot_aot_math`, `godot_aot_text`, `godot_aot_lists` e `godot_aot_gdscript` e rodam junto com os demais testes do Godot. O assar do `NinePatchRect`, as lambdas de corpo, com a captura por valor, a divisão inteira, o `match` de vários padrões, os literais em várias linhas e a cor achatada do preenchimento do `ProgressBar` estão em `godot_canvas.py`, offline; a fixture [parity2d](../tests/fixtures/parity2d) compara os valores da divisão com o Godot.
