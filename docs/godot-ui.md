# Interface do Godot na S31

Abra [Maré Alta](../tests/fixtures/theme/project.godot) no Godot e edite o recurso `Theme` do nó raiz. A cena é um exemplo de menu. **Mostrar rota** muda a legenda, mantém o botão selecionado e habilita **Zarpar**. Ao zarpar, os dois botões somem. Um único script controla a interação no Godot e no perfil [APP1](godot-native-app.md).

## Controles padrões sem Theme

Uma cena feita só com as ferramentas do editor, sem criar um `Theme`, já exporta com o visual do tema padrão do Godot 4. Esse tema é semitransparente: painéis e botões são `#1a1a1a` com 60% de alfa, a barra de progresso mistura um fundo de 30% com um preenchimento branco de 40%. No perfil 2D ES5 o exportador entrega os estilos que o Godot resolve e o runtime mistura com `System.setAlpha` (API 59, incluída na API 62 que o perfil já exige), com cantos arredondados por `fillRoundRect`. No canvas 3D em lote, que não tem `setAlpha`, cada estilo usa a cor já achatada contra o que fica atrás, calculada na exportação. Os ícones do tema passam pelo mesmo fundo, porque o atlas só conhece recorte binário. A exceção é o preenchimento do `ProgressBar`, que entra opaco, na cor achatada sobre o fundo da própria barra, que no Godot ele sempre cobre: direto no painel da S31 a mistura do `setAlpha` lê o pixel de trás com um `readRect` que esse painel não implementa, e o preenchimento some.

| Controle | O que os dois perfis desenham a partir do tema |
| --- | --- |
| Panel e PanelContainer | Fundo com alfa, raio dos quatro cantos e espessuras de borda |
| Button | Estilos `normal`, `pressed` e `disabled` pelo estado do toque, com a cor da fonte de cada estado |
| ProgressBar | Fundo com alfa e raio; preenchimento até o valor, opaco e já achatado sobre o fundo da barra |
| HSlider | Trilho e área com a altura mínima do estilo, o grabber normal, destacado com o dedo e desabilitado |
| CheckBox e CheckButton | Ícones `unchecked`, `checked` e as variantes desabilitadas; a caixa à esquerda, o interruptor à direita |
| HSeparator e VSeparator | Traço do `StyleBoxLine` centralizado como no Godot |

No APP1 a mistura RGB565 agora arredonda em vez de truncar. Um botão do tema padrão sobre o painel saía `(24, 32, 24)` e sai `(32, 32, 32)`; o Godot mostra `(34, 34, 34)`. O [teste do tema padrão](../tests/godot_default_ui.py) compara os dois perfis com a captura do Godot 4.8 antes e depois de marcar os toggles e mover o slider. No APP1 o erro absoluto médio por canal fica abaixo de 1,1 no painel, nos botões e no slider; o botão desabilitado mistura duas camadas em 5 bits e admite até 8. O módulo de teste tem 35.320 bytes.

```sh
xvfb-run -a -s '-screen 0 1024x600x24' .venv/bin/python tests/godot_default_ui.py build/ui-padrao
```

Ainda não têm paridade: `OptionButton`, `MenuButton`, `LineEdit`, `SpinBox`, `ItemList`, `Tree`, `RichTextLabel` e `TabContainer` param a exportação com diagnóstico; o estado de hover usa o estilo normal, porque na tela de toque ele só existe com o dedo; e o texto do perfil ES5 continua na fonte do sistema.

## Como criar um tema compatível

1. No Inspetor do nó raiz, crie um `Theme`. Defina as cores e os tamanhos em Label e Button. Os filhos herdam as definições. Para títulos, use `LabelSettings` e configure a fonte, o tamanho, a cor, o contorno e o deslocamento da sombra.
2. Em Panel ou PanelContainer, ajuste o estilo `panel`. Em Button, use `normal`, `pressed` e `disabled`. O exportador lê o preenchimento, a cor e a espessura de cada borda e os quatro raios de `StyleBoxFlat`. `StyleBoxEmpty` remove o fundo. Para imagens por estado, use TextureButton.
3. Preveja espaço para os textos mais longos. O desenho nativo aceita linhas separadas por `\n` e alinhamento por linha. Em Label, use `autowrap_mode` para quebrar por glifo, por palavra ou por palavra com quebra de termos longos. O [algoritmo nativo](../platforms/godot/aot/flow.h) reconhece espaços e hífens e reaproveita as quebras ao desenhar e medir com `get_line_count()`. As cores dos glifos mudam com o estado do botão. Para manter a seleção depois do toque, ative `toggle_mode`.
4. Para um jogo 3D, configure as ações em Input Map. Com as quatro ações `move_left`, `move_right`, `move_forward` e `move_back`, até três ações adicionais e um reset, o exportador monta um direcional à esquerda. Os demais conjuntos usam duas colunas. O [exemplo 3D](godot-rigidbody.md) combina avanço e salto em um toque.

```sh
.venv/bin/python platforms/godot/export.py tests/fixtures/theme --native-app --preview
.venv/bin/python platforms/godot/export.py tests/fixtures/theme --native-app --zip build/mare.zip
```

PC e Android usam o próprio Godot. Na S31, [scene2d.gd](../platforms/godot/scene2d.gd) consulta o tema resolvido pelo Godot durante a exportação. [ui.py](../platforms/godot/aot/ui.py) prepara máscaras de cobertura de 4 bits para os glifos e símbolos. [ui.h](../platforms/godot/aot/ui.h) compõe o resultado no framebuffer RGB565. A resolução dos controles é independente da resolução do mundo 3D. Em cenas com menu e partida, o direcional virtual aparece quando o mundo 3D está ativo.

O perfil APP1 incorpora caracteres ASCII imprimíveis e caracteres encontrados em textos da cena e scripts, incluindo maiúsculas. A opção `Label.uppercase` usa o mesmo glifo para medir e desenhar cada letra, inclusive em textos como “Navegação”. Conversões que geram várias letras para um único caractere mantêm o caractere original. Fontes maiores e mais tamanhos consomem espaço no módulo. A altura mínima pedida à fonte vetorial é 13 px e o contorno vai até 4 px. Fontes bitmap seguem o caminho de atlas. A tipografia pode diferir em espaçamento, contorno, suavização, entrelinha e forma das letras. Substituição dinâmica de temas, fontes variáveis completas, composição de escritas complexas, desfoque, regras de quebra específicas de cada idioma, estados de foco e hover e todos os tipos de StyleBox ainda não têm paridade. A arte e os textos continuam sendo os do jogo.

### Ícone e texto no mesmo Button

Em [Maré Alta](../tests/fixtures/theme/main.tscn), os botões usam a bússola à esquerda e o barco à direita. No Inspetor, defina `icon`, `icon_alignment` e `vertical_icon_alignment`. Para afastar o texto do desenho, ajuste `h_separation` no tema. As margens de conteúdo do estilo normal delimitam a área útil. O [desenho em C++](../platforms/godot/aot/button_icon.h) reserva espaço para ícones laterais e aplica `icon_normal_color`, `icon_pressed_color` e `icon_disabled_color` só à imagem. A área de toque continua igual. Esses parâmetros de tema são lidos na exportação. As combinações com texto bidirecional, troca de estilo em execução e sobreposição de texto e ícone central não têm paridade verificada.

Para testar a mesma cena no editor, Linux, Windows, Android e S31, abra o projeto do exemplo ou execute na raiz da C3D com os templates instalados.

```sh
.venv/bin/python platforms/godot/export.py tests/fixtures/theme --native-app --all build/mare-alta
.venv/bin/python tests/godot_theme.py build/compare-theme
```

O teste compara os dois ícones em recortes de 28 × 28 e verifica também os botões completos. Com os mesmos ícones na cena, a soma dos erros absolutos nos canais RGB do botão **Mostrar rota** caiu de 553.196 para 29.932. A tela inicial da prévia APP1 ainda difere do Godot 4.8 em 13.435 de 614.400 pixels RGB565. Na S31 com API 70, o módulo de teste de 114.596 bytes abriu com dez nós e heap Duktape do aplicativo igual a zero. As telas inicial, com rota selecionada e em viagem coincidiram com o C++ do PC nos 614.400 pixels de cada captura. As medições das seções seguintes correspondem a versões anteriores do exemplo.

### Sombra e espaçamento de Label

No tema do nó raiz, em `Label`, configure a cor `font_shadow_color` e as constantes `shadow_offset_x`, `shadow_offset_y` e `line_spacing`. A exportação resolve o tema herdado e as substituições de cada nó. Se o Label tiver `LabelSettings`, esse recurso define os valores, inclusive uma sombra transparente. O APP1 desenha primeiro as sombras de uma linha e depois as letras. Isso impede que uma sombra deslocada para a esquerda escureça a letra anterior. O redesenho cobre a posição antiga e a nova, inclusive a parte da sombra fora do controle. Não há expansão do contorno da sombra.

As quebras manuais passam a usar o avanço vertical do Label, inclusive no cálculo da altura quando um script troca o texto. Assim como na quebra automática, o desenho arredonda a posição acumulada em pixels. A distância entre linhas vem da soma da altura e do espaçamento exportados, com mínimo de uma unidade lógica. Espaçamentos fracionários de `LabelSettings` são arredondados na exportação.

Em [Maré Alta](../tests/fixtures/theme/main.tscn), a legenda de duas linhas herda um deslocamento de (−2, 3), a etiqueta de navegação usa (1, 2) e o título usa (1, 3) em `LabelSettings`. Para medir a diferença em relação ao Godot 4.8, [o teste](../tests/godot_theme.py) soma os erros absolutos de cada canal RGB no recorte de 348 × 72 pixels a partir de (605, 232). Usa RGB565 expandido por deslocamento. Os três ensaios usam a mesma cena com o tema novo.

| Texto da legenda | Antes | Com sombra herdada | Com sombra e espaçamento |
| --- | ---: | ---: | ---: |
| Inicial | 712.776 | 684.180 | 136.748 |
| Rota selecionada | 819.640 | 802.564 | 247.060 |
| Em viagem | 812.036 | 796.612 | 244.084 |

Na Guition S31 com CelerOS 1.22.0 e API 70, as três telas coincidiram em RGB565 com o C++ executado no PC. O módulo ocupou 106.896 bytes com dez nós e heap Duktape do aplicativo igual a zero. A tela inicial ainda teve 12.916 pixels diferentes dos 614.400 da referência do Godot. A redução de 80,8% no erro da legenda inicial vale apenas para aquele recorte.

### Suavização das bordas

No Inspetor, use `StyleBoxFlat.anti_aliasing` para suavizar cantos arredondados de painéis e botões. O APP1 avalia a cobertura do arco externo e do limite entre a borda e o preenchimento. Nos cantos em que os dois lados têm espessuras diferentes, mantém o recorte inteiro. A transição tem largura fixa de um pixel. Os ajustes `anti_aliasing_size` e `corner_detail` do Godot ainda não controlam esse cálculo.

No exemplo Maré Alta, o botão **Mostrar rota** usa suavização no estado normal. O estilo pressionado a desativa para testar os dois caminhos. A comparação da prévia C++ com a captura do Godot 4.8 usa a região de 324 × 62 pixels em (612, 358). Ao somar as diferenças absolutas de cada canal quantizado em RGB565 e convertido para a escala de oito bits por deslocamento, o erro passou de 34.660 para 27.684. Na imagem inteira, os pixels com alguma diferença passaram de 8.182 para 8.324 e os pixels com diferença maior que 24 em algum canal caíram de 4.961 para 4.833. As medições usam o tema de teste e a mesma referência nas duas versões.

### Expansão de estilos e controles de toque

Em `StyleBoxFlat`, ajuste as quatro propriedades `expand_margin_*` para estender o fundo, a borda e a sombra sem alterar o layout, o texto ou a área de toque. O APP1 arredonda os valores para pixels da interface e inclui a área anterior e a nova no redesenho. Isso vale para painéis, botões e as duas camadas de ProgressBar. Os indicadores das barras de rolagem internas ainda usam o retângulo original.

Em Maré Alta, **Ocultar rota** avança 7 px à esquerda, 3 acima, 5 à direita e 2 abaixo. O teste compara os dois lados de cada limite com o Godot e verifica a limpeza ao desmarcar. Na Guition S31 com API 70, as três telas coincidiram em RGB565 com a prévia C++ do módulo de 105.428 bytes. Um toque em (608, 389) sobre a faixa adicional manteve a rota selecionada. A tela inicial diferiu da referência OpenGL do Godot 4.8 em 11.948 de 614.400 pixels, incluindo texto e sombras.

Os botões virtuais gerados pelo exportador usam uma tabela comum para suavizar os limites interno e externo do aro. Na exportação, a C3D calcula a cobertura em uma grade de 8 × 8 amostras por pixel em um quadrante. Na placa, o [desenho](../platforms/godot/aot/ui.h) espelha as linhas e mistura a cor do aro com o fundo ou o centro do botão. O perfil ocupa 423 bytes antes do alinhamento e só entra em projetos que usam esses botões.

## Botões de toque em CanvasLayer

Em uma cena 2D ou 3D, crie um `CanvasLayer` com transformação identidade e adicione um `TouchScreenButton`. Em **Action**, indique uma ação do Input Map. Atribua **Texture Normal** e, opcionalmente, **Texture Pressed**. Para uma área de toque diferente da textura, use `CircleShape2D` ou `RectangleShape2D`. Sem textura e com forma, o botão funciona como área de toque invisível. A escala positiva do botão afeta o desenho e a área de toque. O exportador mantém a ordem de camada e Z configurada na cena.

No APP1 o botão atualiza a ação e emite `pressed` ao receber o toque. Sem **Passby Press**, o botão continua ativo até a soltura, mesmo quando o dedo sai da área. Com essa opção, o arraste para dentro ativa o botão e o arraste para fora emite `released`. Ocultar o botão ou o grupo também libera a ação. Retirar o botão da árvore cancela a ação sem emitir o sinal de soltura. O script pode consultar `is_pressed()`, `Input.is_action_pressed()`, `Input.get_action_strength()` e `DisplayServer.is_touchscreen_available()`.

Com a extensão opcional `CELER_APP_TOUCH_V1` do firmware, o APP1 acompanha até cinco contatos independentes. Cada TouchScreenButton mantém o contato que o pressionou. Botões sobrepostos ou de passagem podem compartilhar o mesmo contato. Para sair, toque com dois dedos no terço central da tela nos dois eixos. Com firmware anterior, o aplicativo recebe um contato por quadro e dois dedos encerram a execução. Ainda não há suporte a máscara de bits, rotação do botão, transformação do CanvasLayer ou câmera seguindo a camada. As ações desenhadas na cena dispensam uma segunda cópia em `--touch`. Use essa opção só para as ações complementares.

### Ações entre quadros e passos de física

`Input.is_action_just_pressed()` e `Input.is_action_just_released()` guardam as transições por ação. A consulta em `_physics_process` vale por um passo e a consulta em `_process` vale pelo quadro. Ler uma transição em um deles preserva a leitura no outro. Quando o jogo recebe uma pressão e uma soltura entre passos, as duas consultas retornam verdadeiro no próximo passo, mesmo que `is_action_pressed()` já retorne falso. Uma mudança feita durante um passo de física altera o estado imediatamente e aparece como transição no passo seguinte. Chamar `Input.action_press("jump", 0.0)` mantém a ação pressionada com intensidade zero.

O [teste de ações](../tests/fixtures/action_edges/main.gd) compara o mesmo GDScript no Godot e em C++ com física a 60 Hz e apresentação a 30 e 120 FPS. O [teste do Archipel](../tests/fixtures/platformer_archipel/replay.cpp) exercita um toque curto no botão de salto e na área que combina salto e avanço. Um contato que começa e termina antes que o firmware entregue uma amostra ao APP1 continua fora do alcance do módulo.

### Ações de toque em GDScript

Quando um `TouchScreenButton` muda de estado, o APP1 atualiza `Input` e envia um `InputEventAction` antes do sinal `pressed` ou `released`. Os atalhos do exportador também geram o evento e têm prioridade sobre as áreas transparentes da cena que ficam embaixo deles. Um arraste que permanece sobre o mesmo atalho mantém o estado sem repetir a pressão.

Use `event.is_action_pressed("cycle_camera")` em `_input` ou `_unhandled_input` para reagir uma vez à pressão. Já `Input.is_action_pressed("cycle_camera")` continua verdadeiro enquanto o dedo estiver sobre o atalho, inclusive ao receber o evento de um segundo dedo. As ações digitais expõem `action`, `pressed` e `strength`. O APP1 percorre os nós em ordem inversa e só envia a ação a `_unhandled_input` se ela não tiver sido consumida em `_input`. Essa cobertura se limita à entrada de toque do perfil nativo.

### Joystick analógico em GDScript

No APP1, um script pode receber `InputEventScreenTouch` e `InputEventScreenDrag` em `_input(event)`. O módulo converte a posição do vidro em coordenadas da janela lógica, descontando as bordas. A soltura usa a última posição válida do toque. O índice se mantém até a soltura mesmo que a ordem dos contatos mude. Com apenas o contato primário, o índice é zero. Um arraste só é emitido quando a posição muda.

Use `get_viewport().set_input_as_handled()` para consumir o evento. Isso permite arrastar o joystick sobre um atalho de `--touch` sem ativá-lo. Os controles podem ler e alterar `global_position` em uma hierarquia de controles sem rotação ou escala. Nesse perfil, `get_global_transform_with_canvas().get_scale()` devolve `Vector2.ONE`. As propriedades `pivot_offset` e `@export var pressed_color: Color` vêm da cena.

Para movimentação gradual, use `Input.action_press(ação, intensidade)` e `Input.action_release(ação)`. O módulo combina as intensidades com os botões digitais e consulta a zona morta média das quatro ações em `Input.get_vector()`. O quinto argumento permite definir uma zona morta explícita. Em [Pilot](godot-platformer.md), abra a cena do joystick para ajustar o raio máximo e a zona morta no Inspetor.

O [teste de entrada](../tests/fixtures/finger/oracle.gd) compara 23 estados 2D no Godot e no C++. Pilot compara oito amostras do joystick durante um teste 3D, incluindo a posição da alavanca e o vetor de movimento.

## Conferência visual

Na raiz da C3D, com o ambiente [APP1](godot-native-app.md) configurado, execute o teste com uma tela gráfica ou Xvfb.

```sh
xvfb-run -a -s '-screen 0 1024x600x24' .venv/bin/python tests/godot_theme.py build/tema
```

O teste cria uma cópia temporária, obtém uma captura do Godot, exporta o ZIP e executa o C++ no PC com ASan e UBSan. Também verifica borda, canto, larguras proporcionais, glifo acentuado, botão desabilitado, seleção, sinais e limpeza dos botões ocultos. Aplica limites de regressão à tela inteira e à região dos textos. Para comparar capturas físicas, acrescente `--board pasta` com `board-normal.png`, `board-active.png` e `board-departed.png`, nessa ordem de interação. A comparação com a placa exige igualdade em RGB565. Não há instalação automática.

Na Guition S31 com CelerOS 1.22.0 e API 70, a versão de Maré Alta anterior à suavização tinha 86.420 bytes de CLRN, nove nós e heap Duktape do aplicativo igual a zero. As três telas coincidiram pixel a pixel com a prévia C++ em RGB565. Na tela inicial, 8.166 dos 614.400 pixels diferiram da referência do Godot 4.8 em OpenGL. Essa conta inclui a ilustração e as regiões de cor sólida. Ela mede uma cena específica e não indica a porcentagem de cobertura da API.

## Layout durante a partida

O exportador lê as medidas, margens, separações, alinhamentos, proporções e opções de tamanho de cada Control. No perfil APP1, [layout.h](../platforms/godot/aot/layout.h) calcula os mínimos dos filhos antes dos pais e distribui o espaço dos pais para os filhos. Alterações de texto, tamanho, visibilidade, colunas, proporções e hierarquia solicitam outra passagem antes do desenho.

| Recurso | O que o perfil nativo executa |
| --- | --- |
| GridContainer | Colunas configuráveis, intervalos distintos por eixo, expansão por linha e coluna, inserção e remoção de controles |
| HBoxContainer e VBoxContainer | Alinhamento, separação, tamanho mínimo, preenchimento, expansão ponderada e redução no início, centro ou fim |
| PanelContainer e MarginContainer | Margens do estilo e constantes do tema |
| CenterContainer | Centralização pelo tamanho mínimo do filho |
| ScrollContainer | Arrasto horizontal e vertical, indicador proporcional, limites do conteúdo, margens do painel e recorte do desenho e do toque |
| CheckBox e ButtonGroup | Ícones de seleção do tema, opção independente ou grupo exclusivo definido na cena, `allow_unpress`, estados desabilitados e sinais. Sem ícone extra ou layout da direita para a esquerda. |
| HSeparator e VSeparator | Traço de `StyleBoxLine` com cor, espessura e extensões do tema |
| Button e TextureButton | Ação ao pressionar ou soltar, seleção, toque cancelado, sinais button_down, button_up, pressed e toggled |
| Rect2 | Posição, tamanho, fim, centro, área e inclusão de ponto a partir de get_rect e get_global_rect de controles sem transformação |

O compilador reconhece construções como `Button.new()`, `add_child`, `remove_child`, `queue_sort` e esperas diretas por `get_tree().process_frame` ou `get_tree().physics_frame`. Há oito esperas simultâneas com até 96 posições de variáveis e temporários por função. A retomada preserva os valores locais, inclusive strings e arrays, e verifica se o nó ainda corresponde à instância original. Esperas recursivas, dentro de laços de iteração ou sobre sinais arbitrários continuam fora desse perfil. O erro 88 indica esgotamento ou estado inválido das esperas.

A grade e as caixas usam medidas inteiras. Há diferenças para escrita da direita para a esquerda, âncoras alteradas por script, mudanças de tema em tempo de execução e medidas de textos que mudam durante a partida. A [barra nativa](../platforms/godot/aot/scrollbars.h) usa os estilos de trilho e indicador resolvidos na exportação. É possível arrastar o texto ou o indicador. O arrasto não tem inércia. O estado de ponteiro é sintetizado a partir do último contato. Os recursos variam por tipo de nó.

### Testes de referência

Execute `.venv/bin/python tests/godot_aot.py --local build/compat` com [as dependências do teste](godot-native-app.md#reproduzir-os-testes). Os projetos de teste são importados em cópias temporárias. O Godot gera a referência a cada execução. O teste compara os dados coletados com o código C++ do aplicativo executado no PC com os sanitizadores de memória e comportamento indefinido.

- [Grade](../tests/fixtures/grid/main.gd) verifica 45 valores, incluindo mudança de colunas, botão instanciado pelo script e sinais de slider.
- [Caixas](../tests/fixtures/boxes/main.gd) verifica 77 valores ao ocultar um botão, aumentar o mínimo de outro, redimensionar o painel e retomar a execução após passos de física e de desenho.
- [Botões](../tests/fixtures/buttons/oracle.gd) verifica 121 valores em oito sequências, incluindo desativação durante o toque e saída da área antes de soltar.

O [menu opcional do PinPal](godot-bowling.md#menu-de-toque) usa esse suporte em um jogo 3D. Para Android, inclua o nó raiz da cena de menu no grupo `c3d_hide_touch` para ocultar os controles gerados por `--touch`. Quando o projeto define a largura da tela de referência mas omite o modo de escala, a cópia temporária Android com controles de toque usa `canvas_items` e, se o aspecto também estiver omitido, `expand`. O exportador respeita configurações explícitas de escala.

## Ajustar imagens com TextureRect

Abra [a galeria de teste](../tests/fixtures/texture_rect/project.godot) no Godot 4.8. Execute o projeto e pressione **Alternar ajuste**. O mesmo script muda dimensões, espelhamento e enquadramento na S31. O [desenho APP1](../platforms/godot/aot/texture_rect.h) conserva o retângulo do Control para o layout e calcula separadamente a área pintada. Quando a imagem ultrapassa o controle, o recorte do pai ainda vale. A área anterior é invalidada ao trocar de modo ou ocultar a imagem.

| Objetivo | Propriedade `stretch_mode` |
| --- | --- |
| Ocupar toda a área, permitindo deformação | `STRETCH_SCALE` |
| Repetir a imagem e cortar o último bloco | `STRETCH_TILE` |
| Manter o tamanho da imagem | `STRETCH_KEEP` ou `STRETCH_KEEP_CENTERED` |
| Mostrar a imagem inteira sem distorção | `STRETCH_KEEP_ASPECT` ou `STRETCH_KEEP_ASPECT_CENTERED` |
| Preencher a área sem distorção e cortar o excesso | `STRETCH_KEEP_ASPECT_COVERED` |

Use `expand_mode = TextureRect.EXPAND_IGNORE_SIZE` quando o contêiner puder ficar menor que a textura. As outras opções usam o tamanho da imagem ou calculam uma dimensão mínima a partir da outra, com proporção ou com lados iguais. O layout nativo arredonda as medidas para unidades inteiras. `flip_h` e `flip_v` podem mudar por script. O modo de cobertura conserva as frações no recorte. O ponto de amostragem permanece relativo à imagem inteira durante uma atualização parcial.

Em `TextureRect` com tamanho ou enquadramento dinâmico, escolha `Texture Filter` no Inspetor. O exportador resolve a escolha do controle, dos ancestrais CanvasItem e da janela nessa ordem. Use `Nearest` para preservar pixels nítidos e `Linear` para suavizar ilustrações ampliadas. A seleção fica fixa na exportação. Os modos com mipmaps usam apenas o filtro de base.

Na interpolação bilinear, o módulo guarda duas linhas da textura e combina cada amostra com o fundo antes de interpolar. Isso evita halos na transição para pixels transparentes. Quando as quatro amostras têm a mesma cor e opacidade, uma única mistura com o fundo produz o mesmo resultado, inclusive no arredondamento. O cache vale por uma operação de desenho e ocupa `8 × largura do atlas + 6.144` bytes, além dos metadados. Projetos que usam apenas `Nearest` dispensam essa rotina e seus buffers.

Em projetos 3D com suporte a JOB1, o compilador reserva um segundo par de linhas se ele couber em 4 KiB. Para uma região visível de pelo menos 4.096 pixels, o APP1 tenta dividir o desenho em duas faixas horizontais. Cada núcleo escreve em linhas distintas e o próximo controle só é desenhado depois da conclusão das duas faixas. Se a tarefa estiver indisponível, um único núcleo desenha a região inteira. Veja a [medição com o joystick de Archipel](godot-archipel.md#versão-com-joystick-da-cena-original).

A resolução do atlas pode ser inferior à do controle. O caminho 3D usa paleta de 16 entradas. A filtragem, a precisão RGB565 e os empates de amostragem podem produzir diferenças em relação ao Godot. Fundos fixos de tela inteira em escala simples ainda podem ser preparados no computador durante a exportação.

```sh
xvfb-run -a -s '-screen 0 1024x600x24' .venv/bin/python tests/godot_texture_rect.py build/galeria
xvfb-run -a .venv/bin/python tests/godot_texture_rect.py build/galeria-linear --linear
```

Com `--linear`, a galeria herda o filtro linear e mantém um painel em `Nearest` por escolha local. Como o Godot filtra antes de reduzir para RGB565, o teste mede a diferença média de cor nas bordas. O painel sem interpolação continua com comparação de pixels exatos.

Sem a opção, o teste compara oito regiões de 232 × 224 com o Godot, antes e depois do toque. As legendas ficam fora das regiões. Na execução com Godot 4.8, OpenGL e llvmpipe, houve 399 pixels diferentes na primeira comparação e 339 na segunda, em RGB565. Na comparação independente com a Guition S31, as duas telas inteiras de 1024 × 600, incluindo o texto, coincidiram com a execução do C++ no PC. Para conferir uma nova captura, use `--board pasta` com os arquivos `normal.png` e `adjusted.png`. O teste não grava nada na placa.

## Transparência e cor no APP1

Abra [o cartão de resultado](../tests/fixtures/alpha/project.godot) e pressione **Alternar iluminação**. Os dois fachos usam a mesma textura branca. A propriedade `modulate` do pai afeta os filhos. A propriedade `self_modulate` altera apenas o próprio item. O script troca as cores e ajusta o canal alfa dos pinos sem duplicar a textura. O teste também verifica a restauração do quadro e uma trilha linear de `AnimationPlayer`.

O compilador representa essas cores em ABGR32, com canais limitados a 0–1. Suporta constantes, construtores RGB e RGBA, acesso a canais e trilhas de cor lineares ou em degraus. A API completa de `Color`, HDR e interpolação cúbica ficam fora desse suporte.

No APP1, imagens com transparência parcial recebem uma máscara recortada e comprimida junto com a tipografia. A composição sobre RGB565 usa 33 pesos de 0 a 32. Imagens opacas ou com recorte binário dispensam a máscara. Em 3D, quando há máscaras, cada textura recebe 15 cores visíveis e uma entrada transparente. O caminho JS mantém o recorte binário.

```sh
xvfb-run -a -s '-screen 0 1024x600x24' .venv/bin/python tests/godot_alpha.py build/luzes
```

Para comparar com a placa, acrescente `--board pasta` com capturas `normal.png` e `cool.png` feitas antes e depois do toque. A referência Godot considera a região da arte de 460 × 464. Na iluminação inicial, o erro absoluto médio por canal caiu de 25,81 para 4,24 em uma escala de 0 a 255. Na luz fria ficou em 4,42. A comparação S31 com o C++ do PC usa as telas inteiras e exige igualdade RGB565.

## Molduras com NinePatchRect

No perfil APP1, use [NinePatchRect](../tests/fixtures/nine_patch/main.tscn) para reaproveitar uma textura em painéis de tamanhos diferentes. As quatro margens separam os cantos das bordas. A soma das margens opostas define a largura e a altura mínimas, respeitando também `custom_minimum_size`. O nó pode ser criado na cena ou por `NinePatchRect.new()`.

| Modo de cada eixo | Efeito nas bordas e no centro |
| --- | --- |
| `AXIS_STRETCH_MODE_STRETCH` | Estica a faixa intermediária até preencher o espaço. |
| `AXIS_STRETCH_MODE_TILE` | Repete a faixa no tamanho original e corta a última repetição. |
| `AXIS_STRETCH_MODE_TILE_FIT` | Ajusta a largura ou a altura das repetições para caber um número inteiro delas. |

Selecione os modos horizontal e vertical separadamente. Desmarque `draw_center` para deixar o conteúdo de trás aparecer. Use `region_rect` para escolher um recorte dentro da textura. O retângulo vazio usa a imagem inteira. O [script de exemplo](../tests/fixtures/nine_patch/main.gd) troca a textura, muda as margens e cria uma amostra a partir de outra moldura. A C3D calcula as posições na imagem antes de aplicar o recorte de redesenho, inclusive quando a interface e o atlas usam escalas diferentes.

```sh
xvfb-run -a -s '-screen 0 1024x600x24' .venv/bin/python tests/godot_nine_patch.py build/molduras
```

O teste importa o projeto no Godot 4.8 e compara as nove combinações de eixos em dois estados. O C++ no PC roda com ASan e UBSan. Para comparar com o hardware, acrescente `--board pasta` com as capturas `normal.png` e `adjusted.png`, antes e depois de tocar em **Aplicar ajustes**. O teste exige igualdade de toda a tela RGB565 entre C++ e placa. A comparação com o Godot usa a área de cada moldura e admite diferenças de quantização e amostragem. Este suporte é para `NinePatchRect` no APP1. A opção `nine_patch_stretch` de `TextureProgressBar` permanece separada e sem suporte.

## Medidores com TextureProgressBar

No APP1 2D e 3D, atribua as texturas de fundo, preenchimento e frente no Inspetor. As camadas preservam as tintas e a transparência. Ative `nine_patch_stretch` e ajuste as quatro margens para redimensionar a barra mantendo as pontas arredondadas. A C3D calcula as coordenadas de cada coluna uma vez por camada e recorta a parte preenchida. O gradiente permanece fixo enquanto o valor muda.

Os quatro sentidos lineares aceitam mudanças de `fill_mode`, `value`, `ratio` e `size` por script. As texturas, tintas, margens e o deslocamento são definidos na exportação. Com nove regiões o Godot aplica `texture_progress_offset` às três camadas. Em tamanho natural desloca apenas o preenchimento. Barras radiais e preenchimento bilateral ficam fora deste perfil.

A [cena de medidores](../tests/fixtures/gauge) exercita seis barras. O botão troca a direção, altera o tamanho e muda os valores. Para comparar com o Godot em uma sessão gráfica, execute na raiz da C3D com o GDNC configurado.

```sh
.venv/bin/python tests/godot_nine_patch.py build/gauge --gauge
```

Para incluir a S31, instale o pacote gerado e salve as capturas como `normal.png` e `adjusted.png` em outra pasta, antes e depois de tocar em **Alternar**. Repita o comando com `--board caminho/da/pasta`. A comparação com o Godot admite diferenças de quantização e antialiasing. Entre os dois executáveis APP1 a comparação exige igualdade em RGB565.

## Campo Minado com controles em português

A [variante de interface](../tests/fixtures/campo-minado.patch) usa o [Campo Minado de Awfy](https://github.com/Awfyboy/Minesweeper/tree/8ec5dff0abe22b09c7af14cc0c737143e3493233) sob licença MIT. O patch acrescenta painéis, instruções, estilos de botão e textos em português. As regras e os sprites do tabuleiro permanecem os mesmos. O painel atrás das casas precisa compartilhar a ordem de desenho padrão com as casas adicionadas depois pelo script.

Em uma pasta nova, copie o checkout da revisão usada em [godot_projects.py](../tests/godot_projects.py) e aplique o patch. Para reproduzir a partida de teste, execute na raiz da C3D.

```sh
mkdir -p build/campo
cp -R build/compat/mines/. build/campo/
patch -d build/campo -p1 < tests/fixtures/campo-minado.patch
C3D_AOT_SEED=59 .venv/bin/python platforms/godot/export.py build/campo --native-app --zip build/campo-teste.zip
```

Para jogar com distribuição variável, omita `C3D_AOT_SEED=59`. O teste abre **Difícil** e toca em (332, 96) no vidro de 1024 × 600. O replay no PC contou 288 casas, 40 minas e 109 casas abertas. Na S31, o recorte do tabuleiro original e o da variante coincidiram em RGB565. Um toque de 570 ms em (670, 121) colocou a bandeira e reduziu o contador de 40 para 39.

## Interface durante uma partida 3D

O exportador APP1 reserva a área inteira da tela para os controles de cena em jogos 3D com toque. A mesma escala se aplica ao menu e aos controles sobre a partida. Mudar a resolução do mundo 3D preserva a resolução do texto. Os botões virtuais são desenhados por cima. Reserve espaço para o direcional no canto inferior esquerdo, as ações à direita e o reinício no canto superior direito.

O [Cubio Orbit](godot-cubio.md#cubio-orbit-com-câmera-anticolisão-e-altímetro) usa uma cena filha de um CharacterBody3D com Panel, dois Labels e ProgressBar. O teste confere a posição do painel, o texto em metros e o preenchimento da barra no mesmo C++ usado pelo APP1.

## Espaçamento com FontVariation

Em Label ou Button, crie uma FontVariation na fonte do tema e configure `spacing_glyph` e `spacing_space`. A segunda opção, quando diferente de zero, substitui a primeira após um espaço. O exportador usa a fonte padrão do Godot se a variação não tiver uma fonte base. A medição omite a distância após o último caractere da linha. A mesma regra vale para centralização, quebra por palavra e desenho das sombras.

O contador de [Pilot](godot-platformer.md) usa dois pixels lógicos entre as letras de MOEDAS. No ensaio de rolagem de [godot_aot.py](../tests/godot_aot.py), a variante com dois pixels entre letras e cinco após espaços passou de cinco para sete linhas na primeira largura. Os 24 valores de cada variante coincidiram com o Godot. Este suporte cobre o espaçamento horizontal e não inclui os eixos de fontes variáveis.

## Texto ligado a um objeto 3D

O perfil APP1 aceita `Label3D` com `no_depth_test = true`, escala uniforme, tamanho em unidades do mundo e quebra manual de linha. A C3D projeta a origem e os dois eixos do texto, reaproveita a cobertura dos glifos do sistema de interface e redesenha as linhas ocupadas no quadro anterior. A projeção é afim em torno da origem do texto. Há limitações de perspectiva em legendas grandes e o contorno é aproximado. A orientação em torno de um eixo fixo, a quebra automática e o teste de profundidade continuam fora desse perfil.

[Sentinel](godot-patrol.md) usa as cinco camadas originais de CoinCount e atualiza o número pelo GDScript compilado. Com `double_sided = false` o número pode sair de vista quando o personagem vira. Para informações que devem permanecer visíveis, Patrol mostra o mesmo total em um painel fixo.

### Contador visível ao girar a câmera

Em **Texture Filter** de Label3D, escolha **Linear** para suavizar letras em movimento ou **Nearest** para preservar os pixels da fonte. O APP1 lê essa escolha durante a exportação. Linear interpola quatro amostras do glifo, inclusive nas bordas do contorno. A região fora do glifo é transparente. As variantes com mipmaps e filtragem anisotrópica usam o filtro correspondente no único nível disponível no atlas da C3D. Ao reduzir muito o texto, detalhes finos ainda podem desaparecer.

A C3D acelera o filtro linear quando os eixos do texto ficam alinhados à tela. Calcula a coordenada de cada coluna uma vez por glifo, interpola as duas linhas de origem e só arredonda ao terminar o cálculo horizontal. O caminho usa 770 bytes temporários compartilhados, aceita glifos de até 256 colunas com até 256 pixels de largura visível e exige pelo menos metade da largura original à vista. Letras giradas, maiores ou muito reduzidas usam a amostragem geral. O teste de Archipel compara os dois cálculos com margens recortadas, larguras ímpares e tinta semitransparente.

Em [Archipel](godot-archipel.md) selecione o nó `Player/Skeleton/CoinCount` na cena do jogador. No Inspetor, ative **No Depth Test**, escolha **Billboard → Enabled** e marque **Fixed Size**. Aplique as mesmas opções às quatro camadas filhas. As opções são independentes. Com Billboard, a legenda fica voltada para a câmera. Com Fixed Size, a distância deixa de mudar o tamanho do texto, mas o campo de visão ainda o altera. A C3D lê essas opções durante a exportação.

Use `pixel_size = 0.00185`, fonte de 48 px, contorno de 3 px e deslocamento vertical de 32 px. O gerador mantém as cópias na mesma posição no mundo e reduz o deslocamento em 1,25 px por camada. Isso preserva o relevo do número ao aproximar a câmera. O script original continua atualizando os cinco textos. Para um indicador fora do mundo 3D e independente do campo de visão, use um Label em um Control.

Na verificação com o Godot 4.8 em 1024 × 600, uma legenda de teste com o texto “88”, fonte de 48 px, sem contorno e `pixel_size = 0.005` manteve 131 px de largura a 1, 2 e 4 m com campo de visão de 60°. A 90°, manteve 75 px. Sem tamanho fixo a largura caiu de 131 para 33 px a 60°. O teste C++ de Archipel confere os eixos projetados e a variação de escala ao mudar a distância. As métricas exatas dos glifos podem diferir entre os renderizadores.
