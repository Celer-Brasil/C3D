# Um projeto Godot em quatro destinos

No Godot 4.8, copie [addons/c3d](../examples/godot/addons/c3d) para o diretório `addons` do projeto, ative o plugin C3D e salve as cenas. Abra **Projeto → Ferramentas → C3D - Exportar para PC, Android e CelerOS**.

1. Em **Ferramentas**, indique a pasta da C3D e, para APP1, o executável do GDNC. Os caminhos ficam nas configurações locais do editor. As variáveis `C3D_ROOT` e `GDNC` têm prioridade quando definidas.
2. Escolha os destinos e uma pasta fora do jogo. Para a S31, **Jogo em C++ (APP1)** mostra os limites de nós e de memória do Bullet, a escala do quadro 3D, a pintura rápida, a medição de tempos e o [modo compacto](godot-native-app.md#modo-compacto-para-3d). O campo de ações de toque vale para S31 e Android.
3. Use **Salvar opções** para compartilhar o perfil em `c3d.export.json`, ao lado de `project.godot`. Veja o [exemplo do PinPal](../tests/fixtures/pinpal/c3d.export.json). O arquivo não contém caminhos de ferramentas, a porta da placa ou a pasta de saída.
4. Clique em **Exportar selecionados**. O diálogo usa as opções visíveis mesmo antes de salvar e confirma a substituição de arquivos existentes. Mantenha o editor aberto. É possível ocultar e reabrir a janela durante a exportação.

No terminal, o addon é instalado apenas nas cópias temporárias. A partir da raiz da C3D, passe a pasta que contém `project.godot` e uma saída fora dela.

```sh
.venv/bin/python platforms/godot/export.py caminho/do/jogo --all build/jogo
```

O comando lê o perfil salvo e tenta os quatro destinos. Na S31, opções explícitas da linha de comando têm prioridade sobre as variáveis de ambiente, que têm prioridade sobre os valores salvos. Sem perfil, permanecem os padrões do exportador. Se faltar um template, os demais continuam e o comando termina com erro indicando qual destino falhou. Os executáveis, o APK e o ZIP usam o nome da pasta de entrada. Cada execução pode substituir os arquivos de saída de mesmo nome.

| Destino | Opção individual | Execução |
| --- | --- | --- |
| Linux x86-64 | `--linux build/jogo.x86_64` | Godot release com PCK embutido |
| Windows x86-64 | `--windows build/jogo.exe` | Godot release com PCK embutido |
| Android arm64 e x86-64 | `--android build/jogo.apk` | Godot debug, assinatura de teste |
| CelerOS Guition S31 | `--zip build/jogo.zip` | C3D seleciona o perfil pela árvore da cena |

O fluxo foi testado em Linux com Godot 4.8, Python 3.14, Pillow, NumPy e Node.js. Use o [ambiente da C3D](../examples/godot/README.md#experimentar-no-linux). Instale os templates correspondentes à versão do editor. O APK requer JDK, SDK Android com cmdline-tools/latest, build-tools, plataforma e chave de depuração. No Linux o conversor usa uma cópia das configurações do editor, com fallback para `JAVA_HOME`, `ANDROID_HOME` e `~/.android/debug.keystore`. O ID de teste começa por `local.c3d.g` e deriva do nome da pasta. Use pastas distintas. Para testar Vulkan no lugar de OpenGL ES, acrescente `--android-renderer mobile`. Os presets são genéricos. Para publicação com assinatura própria, plugins de distribuição ou filtros especiais, configure o preset nativo do projeto.

Importe apenas projetos confiáveis. A importação, os autoloads e a execução de scripts de editor podem executar código com os privilégios do usuário. A cópia temporária preserva os arquivos de origem, sem isolar a máquina.

Veja o [perfil dos addons compartilhados](godot-addons.md) e a [flora procedural](godot-flora.md) para usar os geradores do Godot na exportação.

## Verificar e instalar na S31

Para compilar a lógica e a árvore 2D ou 3D com Bullet em C++ com GDNC, veja [aplicativos nativos APP1 na S31](godot-native-app.md). Desde 2026-12-31 é o perfil padrão dos jogos na Loja e o ES5 é a alternativa. Ative-o com `--native-app` ou salve `"runtime": "app1"` no perfil do projeto.

O [guia de interface](godot-ui.md) mostra temas herdados e controles por toque. O [teste de RigidBody Character 3D](godot-rigidbody.md) mede a criação de corpos durante a partida.

```sh
.venv/bin/python platforms/godot/export.py --doctor
.venv/bin/python platforms/godot/export.py caminho/do/jogo --check --report build/check.json
.venv/bin/python platforms/godot/export.py caminho/do/jogo --preview
.venv/bin/python platforms/godot/export.py --devices
.venv/bin/python platforms/godot/export.py caminho/do/jogo --deploy PORTA
```

Use USB ou um IP pareado, com o SDK do CelerOS em `../CelerOS` ou `CELEROS_ROOT`. O exportador verifica a leitura do microSD e confere o destino em `/sd/apps`. Se já existir uma cópia na memória interna com o mesmo nome ou se a pasta de destino contiver arquivos alheios ao pacote, a instalação para antes da sincronização. Depois dessas verificações, o instalador encerra o app atual, sincroniza os arquivos no cartão e solicita a abertura do jogo. A prévia grava um PNG em `build/godot/`. Com o [addon](../examples/godot/addons/c3d) ativado, as mesmas opções de verificação, prévia e instalação ficam em **Projeto → Ferramentas**. O preset **CelerOS S31** exporta o ZIP. Salve a cena 2D antes de exportar.

No perfil 2D, depois que o Godot carrega as cenas, `--check` reúne no mesmo relatório os nós incompatíveis e os erros de tradução dos scripts encontrados. O diagnóstico indica a cena e o nó ou o arquivo e a função. A verificação interrompe a geração do pacote se encontrar incompatibilidades. No perfil 3D, o `--check` também compila o módulo da S31 quando o SDK e a cadeia RISC-V estão instalados e compara a imagem com o limite do carregador.

`--doctor` confere as sete ferramentas do caminho de exportação e diz o que instalar, e, em um grupo à parte, o que `--android` e `--all` pedem: JDK, SDK do Android, keystore de depuração e modelos de exportação do Godot; desde a quarta rodada, também o GDNC, que só o `--native-app` pede e precisa ser da mesma versão do editor. `--devices` lista as S31 ao alcance do `celerctl`. `--report ARQUIVO.json` grava os erros, os avisos, as perdas na S31, as otimizações que a exportação aplicou sozinha e o tamanho da imagem; com `--all`, o destino CelerOS grava o próprio relatório. No diálogo de instalação do editor, a porta da única S31 ao alcance é preenchida sem travar o editor.

Em cenas 3D de câmera livre, a S31 ajusta a escala de 2× até 6× pelo custo medido de cada quadro. Ajuste ou desative com `"adaptive"` em `c3d.export.json`. As [vinte melhorias de compatibilidade](godot-compat.md) descrevem cada item, o que a placa faz sozinha e o que ficou de fora.

### Botões de toque para jogos de teclado

Passe `--touch` à CLI para mapear ações do InputMap nas margens do jogo na S31 e na parte inferior do Android. Separe as colunas com dois-pontos e até quatro ações por coluna com vírgulas. As ações seguem a ordem de cima para baixo. O perfil reserva espaço nas laterais, aceita ações simultâneas e dispensa a permissão de periféricos do S31. Para sair, toque com dois dedos dentro da área do jogo. O perfil fornece o estado das ações para consulta via Input. No Android, a cópia temporária recebe um autoload com TouchScreenButton. Os controles de PC são preservados.

```sh
.venv/bin/python platforms/godot/export.py caminho/2d/pong --zip build/pong.zip \
    --touch left_move_up,left_move_down:right_move_up,right_move_down
.venv/bin/python platforms/godot/export.py caminho/2d/kinematic_character --all build/jogos \
    --touch move_left,move_right:jump
```

### Corpos rígidos 2D e 3D na S31

Veja [PinPal Bowling](godot-bowling.md) para exportar e testar um jogo completo com menu, câmera móvel, colisões, raios e placar. O [teste de Cubio](godot-cubio.md) compara o movimento do personagem, a câmera e duas plataformas no Godot e na C3D e gera os quatro pacotes.

Para corpos rígidos, o exportador escolhe Box2D e Bullet automaticamente e usa a frequência do projeto. A opção de física 2D nativa abaixo é independente dessa seleção. Consulte [física no C3D](godot-physics.md) para os exemplos, recursos cobertos, medições e limites da cena mista.

### Física 2D nativa na S31

No diálogo de exportação, marque **S31 · Física 2D nativa**. O campo de toque ao lado aceita a mesma lista de ações de `--touch`. Para o jogo de plataformas, use `move_left,move_right:jump`. A seleção de física afeta apenas o ZIP do CelerOS. No terminal, use o mesmo parâmetro para verificar, exportar ou instalar.

```sh
.venv/bin/python platforms/godot/export.py caminho/2d/kinematic_character --all build/jogos \
    --physics-2d native --touch move_left,move_right:jump
```

A opção experimental compila [physics2d.cpp](../platforms/godot/physics2d.cpp) com o SDK do CelerOS e a cadeia de compilação RISC-V do S31. O módulo `world.bin` registra as formas uma vez, mantém as posições e calcula contatos, plataformas e movimento. Scripts, sinais e animações continuam no Duktape. A ponte transmite números em Q16.16 e seno e cosseno em Q2.30. No teste o módulo ocupou 5.736 bytes no cartão, 31.776 bytes de dados estáticos e 4 KiB de área de trabalho. A prévia em Node usa a implementação JS mesmo ao gerar um ZIP nativo.

Use uma cena sem autoload, com raiz Node ou Node2D sem transformação e corpos como filhos diretos. O limite é de 30 corpos e áreas no total, 256 formas e oito deslizamentos por passo. Mantenha posições e velocidades no intervalo de −32.768 até menos de 32.768. Formas fixas podem acompanhar corpos animados. O filtro conservador rejeita, entre outros exemplos, alterações diretas de posição, mudanças na hierarquia, acessos por índice e parâmetros de física dinâmicos. Para esses projetos, use `--physics-2d script` ou deixe a opção desmarcada. A instalação pelo exportador confere a identidade e o conteúdo do módulo anterior antes de permitir sua remoção ao voltar para JS.

## O que chega ao ESP32

- **3D com Bullet** usa uma árvore ES5 no Duktape e módulos nativos para física e desenho. Com `--native-app`, o [perfil APP1](godot-native-app.md) compila também scripts e árvore em C++, como no [PinPal Bowling](godot-bowling.md).
- **3D sem Bullet** segue o [perfil nativo CLRN](../examples/godot/README.md#programar-os-objetos), com malhas, animações e um subconjunto de GDScript compilado em C++: desde a terceira rodada, enums, constantes de classe, globais do Godot, `match`, `in` e mais funções matemáticas. Confira os limites de geometria, física, materiais e memória no guia.
- **2D** usa um [extrator do Godot](../platforms/godot/scene2d.gd), um [tradutor de GDScript](../platforms/godot/script2d.py) e uma [árvore de nós ES5](../platforms/godot/tree2d.js) no Duktape do CelerOS. Requer PSRAM, API 62 ou superior e microSD. O perfil padrão dispensa o módulo CLRN e, sem física 2D, pinta só a região antiga e a nova de cada sprite movido por script. A física 2D nativa é opcional. A seleção aceita raiz CanvasItem ou Node com CanvasItem e sem Node3D.
- **PC e Android** executam o projeto com o runtime do Godot, sujeito aos recursos do template de cada plataforma. A conversão para ESP32 cobre uma parte da API. O resultado de `--check` inclui compilação, lint quando o SDK está disponível e execução da primeira tela no Node para o perfil 2D. Não garante equivalência de todos os caminhos do jogo.

| Área 2D | Cobertura atual | Limites conhecidos |
| --- | --- | --- |
| Cenas | UID e res://, autoload de scripts, instâncias, Node.new, Node2D.new, add_sibling, reparent, is_ancestor_of, referências $ e %, troca de cena, grupos, _enter_tree, _ready, _exit_tree, queue_free e Timer | Caminhos literais, nomes únicos simplificados, sem carregamento arbitrário. Ao trocar de pai, use transformações 2D sem escala. Control só preserva posição |
| Eventos | Sinais no editor e por código, connect, disconnect, is_connected, bind, unbind, chamadas diferidas, conexões únicas, child_entered_tree, child_exiting_tree, child_order_changed, call_group e set_group | Argumentos do editor restritos a valores escalares. Cenas sem colisores fazem uma passagem de física por quadro |
| Corrotinas | await em sinais, temporizadores, process_frame, physics_frame e chamadas a outras corrotinas. Retornos, if, for e while com variáveis locais | Use await em instrução isolada, atribuição simples ou retorno. Sem match em corrotinas ou await dentro de uma expressão maior |
| GDScript | Funções, recursão, propriedades, @export, @onready, enums, match, laços, lambdas de qualquer aridade, com corpo de expressão ou de instruções e captura por valor como no Godot, Callable guardada chamada com `.call()`, `Array.map` e `Array.reduce`, arrays, dicionários (inclusive em `for`), String com `format`, matemática do Godot, `/` inteiro e `%` entre inteiros como no Godot, `match` de vários padrões, Callable de método, Tween, metadados | `Object.call()` dinâmico, um `float` sem tipo declarado vale pelo valor (`9.0` é `9`), vetores como arrays, sem C#, GDExtension ou paridade geral de Variant |
| Interface | Label, Button, TextureButton, HSlider, ColorRect, Panel, ProgressBar, CheckBox, CheckButton, HSeparator, VSeparator, GridContainer dinâmico, Rect2 básico, containers pré-calculados e subviewport simples. O [tema padrão do Godot](godot-ui.md#controles-padrões-sem-theme) chega com alfa, cantos e estados | Layout inicial do Godot, sem redistribuição geral de âncoras e containers. Ordem da árvore, fontes nativas ou fonte de imagem com uma faixa de caracteres |
| Desenho | Sprite2D com `hframes`/`vframes`, `region`, `offset` e troca de `frame`, TextureRect com `stretch_mode` e `flip`, TextureProgressBar com texturas, NinePatchRect com margens, região e `draw_center`, câmera com `offset` e limites (`limit_*`, `limit_enabled`), atlas PNG, opacidade, posição e rotação no AnimationPlayer | Atlas físico de até 1024 × 1024, RGB565 e transparência binária com chave de cor livre. Giro visual animado em 32 orientações. Sem shaders, zoom, arrasto automático ou suavização de câmera |
| Física | Area2D, StaticBody2D, CharacterBody2D, camadas, máscaras, move_and_collide, move_and_slide, piso, rampas e plataformas móveis | Retângulos e círculos. Resposta aproximada nas quinas, sem RigidBody2D, juntas ou polígonos gerais. Respeita os passos fixos e o máximo de passos por quadro. A simulação pode ficar mais lenta que o relógio |
| Mapa | TileMapLayer quadrado, imagens do atlas e fusão de retângulos de colisão adjacentes | Mapa estático. Sem edição de células no runtime ou colisões arbitrárias |
| Áudio | AudioStreamPlayer curto, PCM de 16 bits de 8 a 48 kHz até 250 ms, tocado depois do quadro | Sem loop, pitch, barramento ou mixagem. Reprodutores fora do limite ficam mudos, com aviso no relatório |
| Entrada | Ações do InputMap, _input, _unhandled_input, toque, mouse, teclado HID, botões e eixos de um gamepad, get_axis e get_vector | Ações ui_ referenciadas literalmente, teclas comuns e um ponteiro. Em gui_input, toque longo de 450 ms representa o botão direito. Dois dedos saem |
| Persistência | FileAccess de texto em user:// e JSON via Storage privado do pacote | Valores pequenos, até 4 KiB por chave, caminhos mapeados para chaves de 32 bits, sem sistema de arquivos geral |

A [segunda rodada de paridade](godot-compat.md#segunda-rodada-paridade) detalha o Tween, as funções de GDScript, as constantes de classe e os nós acima, com o que continua de fora. A [terceira](godot-compat.md#terceira-rodada-paridade) cobre o toque no lugar do mouse, o NinePatchRect, as lambdas de corpo, os limites da Camera2D e o GDScript do perfil 3D nativo. A [quarta](godot-compat.md#quarta-rodada-o-que-quebra-os-jogos) traz a divisão inteira e o `match` de vários padrões, o desenho parcial sem física, o ProgressBar na S31, a matemática do APP1 e o `load()` com recusa na exportação. A [quinta](godot-compat.md#quinta-rodada-o-gdscript-do-dia-a-dia-no-app1) é do APP1: todas as recusas de uma vez, os métodos de `String`, `Array` e `Dictionary`, `JSON` geral, enum e constantes, singletons, `Object.set/get/call`, `typeof` e `str()` no formato do Godot.

[GridContainer](../platforms/godot/control2d.js) recalcula as linhas e colunas ao adicionar, remover ou ocultar controles, mudar as colunas ou chamar `queue_sort()`. Usa mínimos, separações e opções de preenchimento e expansão, em ordem da esquerda para a direita. O mínimo intrínseco vem do Godot na exportação. Para texto alterado em execução, use `custom_minimum_size` suficiente, pois o runtime não refaz a medição tipográfica. Os controles aceitam consultas de visibilidade, retângulos locais e globais. Botões de alternância e sliders têm setters com e sem sinal. Button e TextureButton emitem `button_down`, `button_up` e `pressed`, respeitando `action_mode`. O runtime expõe `is_hovered()`, `get_draw_mode()` e os estados de BaseButton. Em tela de toque `is_hovered()` é sempre falso, como um `BaseButton` sob toque no Godot, e o destaque interno só dura enquanto o dedo está no controle. TextureButton usa as texturas normal, pressionada e desativada; Button com estilo usa os estilos `normal`, `pressed` e `disabled` do tema. O perfil não reproduz navegação de foco, máscaras de clique nem todos os modos de escala do Godot.

O exportador inclui o leitor de entrada quando os scripts usam Input, InputMap ou callbacks de entrada. A permissão `input` permite ler o teclado e o estado do controle pelo barramento do CelerOS. Os periféricos precisam de drivers ativos na placa. Os testes de teclado e gamepad usam eventos simulados.

## Testes de integração reproduzíveis

```sh
.venv/bin/python tests/godot_canvas.py
.venv/bin/python tests/godot_events.py
.venv/bin/python tests/godot_node.py
.venv/bin/python tests/godot_doctor.py
.venv/bin/python tests/godot_compat.py
.venv/bin/python tests/godot_compat2d.py
.venv/bin/python tests/godot_parity2d.py
.venv/bin/python tests/godot_camera2d.py
.venv/bin/python tests/godot_projects.py
.venv/bin/python tests/godot_physics.py
.venv/bin/python tests/godot_batch.py
```

- `godot_canvas.py` testa o compilador e a árvore 2D offline.
- `godot_node.py` confere a repetição do Node com um executável falso que cai, trava ou recusa: normal, `--single-threaded`, `--single-threaded --jitless`, e a passagem direto ao modo estável depois da primeira queda. `godot_doctor.py` monta um diretório pessoal vazio e depois completo e confere o que o `--doctor` diz de cada item do Android e do GDNC. `godot_compat.py` exporta o projeto [compat](../tests/fixtures/compat) e verifica a cor de fundo, a proporção da janela, o barramento do InputMap, a escala adaptativa, o relatório do `--check` e a prévia. `godot_compat2d.py` exporta o projeto [compat2d](../tests/fixtures/compat2d) e verifica os quadros do Sprite2D, o recorte, o `offset`, Panel, ProgressBar e o efeito de áudio curto. `godot_parity2d.py` e `godot_camera2d.py` rodam o app exportado no Node e comparam com o Godot quadro a quadro: Tween, funções de GDScript, TextureRect, TextureProgressBar, NinePatchRect e os limites da Camera2D. Veja as [vinte melhorias](godot-compat.md#testes).
- `godot_events.py` executa cinco cenas no Godot e compara a ordem e os valores observados no ZIP executado pelo Node. A cena de eventos também mostra na tela se a sequência de 24 valores coincide na S31. A segunda testa ações personalizadas, propagação de eventos e zona morta do analógico. A [grade](../tests/fixtures/grid) compara 45 valores, incluindo sinais, tamanho e posição de controles adicionados em execução. A [cena de ciclo de vida](../tests/fixtures/lifecycle) compara 60 valores, incluindo a troca de pai, os sinais de entrada e saída de um ramo, a ordem de descarte, os índices dos irmãos e a validade de referências após a liberação. O [teste de botões](../tests/fixtures/buttons) compara 121 valores, incluindo a ordem dos sinais, cancelamento ao arrastar e desativação durante um toque. Também verifica a seleção de textura do pacote.
- `godot_physics.py` usa os dois projetos oficiais abaixo e o manifesto de arquivos em `tests/godot_physics.json`. Verifica cada blob antes da importação, inclui a licença MIT na cópia de trabalho e compara 12 amostras de movimento com o Godot a 120 Hz. Use `--local build/compat/physics` para reutilizar os arquivos sob `2d/` e a licença da raiz. O teste de desenho compara 145 quadros de cada jogo com um framebuffer sintético, incluindo transparência, copySprite e o recorte com setClip. Com `--native`, compila também o módulo CLRN e executa a mesma fonte C++ via N-API no computador. Requer um compilador C++17 e cabeçalhos do Node em `/usr/include/node` ou `NODE_INCLUDE`.
- `godot_batch.py` abre o editor em um projeto isolado e verifica os quatro formatos de saída, a pasta de destino e o aviso de substituição. Requer os templates e o SDK Android. Use `--profile caminho/do/PinPal` para salvar o perfil APP1, fechar e reabrir o editor em ambiente isolado e verificar as quatro saídas. Para testar o diálogo com CLRN e controles de toque, acrescente `--physics build/compat/physics/2d/kinematic_character`.
- `godot_projects.py` baixa revisões fixas em diretórios temporários, verifica que os projetos continuam limpos, exporta os jogos e exercita os módulos dos ZIPs em Node. O [teste de interface](../tests/godot_ui.js) compara os pixels de 38 quadros de Snake e 47 de Campo Minado com o redesenho integral num framebuffer sintético. Para repetir com clones existentes, use `--local build/compat` com as subpastas `snake` e `mines`. Esses testes não instalam jogos nem enviam toques à placa.

| Projeto sem alterações | Casos automatizados | Guition S31 física |
| --- | --- | --- |
| [snake.gd, CC0](https://github.com/MCMLXXXV/godot-snake-game/tree/756094763f49f2d74a24114a14d841a1b6aa287f) | 10 scripts, dois autoloads, quatro cenas incluindo o segmento dinâmico. Início, pausa, crescimento, pontuação, velocidade, colisão, retorno ao título, releitura do recorde | Início, movimento, direção, pausa e retomada. Amostra inicial de 25 FPS durante a partida |
| [Minesweeper, MIT](https://github.com/Awfyboy/Minesweeper/tree/8ec5dff0abe22b09c7af14cc0c737143e3493233) | Geração de 100, 192 e 288 casas, primeira jogada segura, abertura recursiva, bandeiras, derrota e vitória em grade personalizada | Fácil, difícil, bandeira e grade de 8 × 11 com 16 minas. Amostra inicial de 5 FPS em 288 casas |
| [Pong, MIT](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/2d/pong) | Movimento simultâneo, impacto, retorno da bola e limites das raquetes | Comandos simultâneos nas duas laterais |
| [Kinematic Character 2D, MIT](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/2d/kinematic_character) | Roda, gravidade, salto, plataforma de mão única, rampa, sinal de vitória | Queda, deslocamento e salto |

As medições da tabela antecedem a otimização de interface e são leituras pontuais de `celerctl top` em janelas de 1.022 ms para Snake e 1.191 ms para Campo Minado, CelerOS 1.22.0, API 70, CPU a 320 MHz e tela de 1024 × 600. As interações físicas usaram toques injetados pelo celerctl. Os sete arquivos de cada pacote foram relidos da placa e comparados com a compilação local. A execução do jogo é local no ESP32.

## Perfil de desempenho do runtime 2D

Ensaios com os projetos originais no Guition S31 a 320 MHz, CelerOS 1.22.0, API 70. O ensaio fixo aquece por seis quadros e mede 48, sem toques. Cada quadro avança 1/15 s de jogo. São quatro passos de 60 Hz no Pong e oito de 120 Hz nas plataformas. Os valores são milissegundos por quadro, com média e percentil 95. As linhas finais comparam o mesmo desenho e a mesma animação.

| Versão | Pong | P95 Pong | Plataformas | P95 plataformas |
| --- | ---: | ---: | ---: | ---: |
| Base com subpassos ociosos eliminados | 57,83 | 60 | 246,21 | 254 |
| Filtragem de contatos, formas reutilizáveis, nós ativos e espera de 1 ms | 40,33 | 42 | 152,40 | 160 |
| Transformações reutilizadas e ramos sem desenho excluídos | 28,15 | 30 | 114,54 | 121 |
| Apenas troca da física JS por CLRN na linha anterior | — | — | 71,63 | 73 |
| CLRN e interpolação direta das animações | — | — | 60,96 | 62 |
| Recorte por regiões e animações otimizadas, física JS | 10,40 | 11 | 78,50 | 86 |
| Recorte por regiões e animações otimizadas, física CLRN | — | — | 30,54 | 33 |

O primeiro compositor parcial dependia de `System.copySprite`. Os contadores na S31 mostraram zero chamadas e nenhum quadro no caminho parcial. O runtime agora também usa `setClip` com `pushSprite`. Agrupa até quatro regiões, restaura o fundo e repõe as camadas em ordem. Em 145 quadros das plataformas, o teste sintético tocou 3,2% dos pixels do redesenho integral, com imagens idênticas. No perfil com física, interfaces com texto ou controles complexos voltam ao desenho integral.

| Etapa final em ms por quadro | Pong JS | Plataformas JS | Plataformas CLRN |
| --- | ---: | ---: | ---: |
| Fundo e controles | 0,19 | 0,06 | 0,10 |
| Física total, incluindo callbacks | 3,50 | 65,31 | 17,44 |
| Processamento fora da física | 1,46 | 0,67 | 0,77 |
| Árvore visual e desenho | 2,81 | 9,10 | 9,06 |
| System.delay, apresentação e serviços do SO | 1,42 | 2,04 | 2,06 |

Os totais também incluem leitura de entrada e instrumentação. Em CLRN, consultas de área e movimento custaram 1,35 e 4,19 ms dentro da física. O contador de sincronização separado mede apenas a função JS. O módulo nativo atualiza as formas ao receber as poses. O custo de 30,54 ms fica abaixo dos 66,67 ms disponíveis para oito passos. A versão JS ainda excede esse orçamento.

**Tempo real.** Em outro ensaio de 480 quadros instrumentados, usando o relógio da placa sem toques, as plataformas com CLRN levaram 13,39 ms por quadro em média, mediana de 14 ms e P95 de 18 ms. A média de 1,61 passos por quadro corresponde a aproximadamente 120 passos por segundo e 74,7 iterações do jogo por segundo. A taxa física de atualização do painel não foi medida. O contador de interface de `celerctl top` variou de 23 a 67 FPS em amostras curtas do jogo sem instrumentação, e de 100 a 102 no Pong. A S31 recebeu comandos simultâneos nas raquetes, deslocamento e salto no cenário de plataformas. As versões jogáveis foram relidas e comparadas com os pacotes locais.

**Precisão.** Em dois percursos de 1.200 passos com movimento e saltos, a maior distância entre as posições das versões JS e C++ foi de 0,0029 px com um passo por quadro e 0,0007 px com oito. As contagens de contatos e os colisores coincidiram. Frente ao Godot, o maior desvio em doze amostras separadas por 0,5 s de queda da roda foi de 5,36 px em ambos os casos. A aproximação de colisões ainda precisa de trabalho.

### Interfaces sem física e redesenho parcial

No Campo Minado em dificuldade alta, o runtime antigo gastava 196,7 dos 224,3 ms de cada ciclo parado redesenhando a mesma tela. O [renderizador](../platforms/godot/draw2d.js) agora guarda a ordem de desenho e os limites dos controles. Quando muda uma textura, um texto ou o valor de um slider, recompõe as regiões afetadas com as camadas sobrepostas. Mudanças estruturais e casos sem recorte seguro ainda exigem redesenho completo. Sem mudança visual, o jogo continua processando entrada, scripts e temporizadores, com espera solicitada de 8 ms. O contador de apresentações do sistema pode cair para uma por segundo quando só o relógio muda.

O [runtime](../platforms/godot/tree2d.js) também reutiliza dados de instâncias da mesma cena, reduz o custo de conexões locais e restringe a busca por controles tocados em grades grandes. Em uma versão intermediária, criar a grade excedeu o tempo de execução contínua do Duktape. O runtime agora cede tempo ao CelerOS durante lotes longos de criação e remoção de nós.

O [ensaio](../tests/godot_profile_mines.js) usa o mesmo projeto MIT sem alterações na S31 a 320 MHz, semente 59 e passos de tempo controlados. A primeira jogada abriu 109 das 288 casas nas duas versões. Valores em milissegundos, com a espera e os serviços do sistema incluídos no total dos ciclos.

| Operação | Antes | Depois | Desenho antes | Desenho depois |
| --- | ---: | ---: | ---: | ---: |
| Inicializar a árvore | 846 | 960 | — | — |
| Primeiro quadro da grade fácil | 202 | 166 | 82 | 132 |
| Trocar para a grade difícil | 1328 | 1270 | 197 | 304 |
| Sem alteração visual, média de 24 ciclos | 224,3 | 9,7 | 196,7 | 0,3 |
| Pressionar uma casa | 237 | 12 | 199 | 0 |
| Abrir as 109 casas | 889 | 424 | 198 | 136 |
| Marcar bandeira | 239 | 33 | 198 | 26 |
| Atualizar relógio | 226 | 19 | 197 | 14 |

Cada ação é uma amostra do ciclo correspondente. A abertura e a bandeira medem o ciclo em que o toque é solto, excluindo a duração do gesto. Os números não medem a latência até o painel. Dos 9,7 ms em repouso, 8,2 ms foram gastos em espera e serviços. O ganho é maior nas atualizações locais. Nesta primeira otimização, a inicialização piorou 114 ms e o desenho de uma grade inteira ficou mais caro. Na troca de dificuldade, 942 ms ficaram fora do desenho e da espera final.

### Criação e remoção de nós

A avaliação seguinte separa os custos no próprio ESP32. O modo `--lifecycle` faz uma troca de 100 para 288 casas, depois recria o tabuleiro de 288 casas três vezes. A tabela mostra a mediana das três recriações, em ms. A base já inclui o redesenho parcial descrito acima.

| Etapa | Base | Após otimizar a árvore |
| --- | ---: | ---: |
| Ciclo completo | 1718 | 865 |
| Descartar as 288 casas anteriores | 534 | 42 |
| Instanciar as 288 cenas | 292 | 238 |
| Anexar os filhos | 47 | 55 |
| Desenhar | 308 | 302 |

Os ciclos completos levaram 1718, 1692 e 1725 ms na base e 865, 863 e 872 ms após a mudança. O cronômetro de instanciação inclui a inicialização dos scripts e as conexões persistentes, com medianas finais de 66 e 37 ms respectivamente. O total também inclui o código do jogo, a entrada, a instrumentação e o tempo cedido ao sistema. A mediana de cada etapa é independente.

O descarte antigo fazia uma busca e deslocava o restante da lista a cada remoção. Agora `queue_free()` respeita a ordem dos pedidos e agrupa irmãos consecutivos quando são folhas sem callbacks de saída, sem observadores da hierarquia e sem física. Se houver observadores, o caminho individual preserva a visibilidade das alterações em cada callback. O runtime também inicializa vetores por instância sem passar pelo agendamento de layout e evita alocar um Rect2 para ler apenas o tamanho da viewport. Cada script continua recebendo uma cópia do tamanho.

Ao repetir o ensaio `--mines` sem os cronômetros internos, a inicialização foi de 960 para 739 ms e a troca da grade fácil para a difícil passou de 1270 para 817 ms. A abertura de 109 casas levou 404 ms, a bandeira 34 ms e o relógio 19 ms. Em repouso, a média foi de 9,1 ms. A reconstrução visual completa ainda custa 288 ms nesse ensaio, mesmo que a nova grade seja igual à anterior. O ensaio abaixo separa essas etapas.

### Reutilização do desenho e dos alvos de toque

O modo `--canvas` mede a troca inicial de 100 para 288 casas e mais três reconstruções de 288 casas. Ele usa o mesmo percurso antes e depois da alteração no renderizador da C3D. Os tempos incluem o custo de instrumentação, diferente do ensaio `--lifecycle`. A etapa visual engloba a travessia, os alvos de toque, a preparação dos retângulos, a pintura, o texto e as cópias. A travessia exclui as chamadas ao renderizador. A resolução do relógio é de 1 ms.

| Operação na S31 | Antes | Depois |
| --- | ---: | ---: |
| Troca inicial, ciclo completo | 820 ms | 713 ms |
| Troca inicial, etapa visual | 336 ms | 244 ms |
| Troca inicial, cópias de textura | 288 em 91 ms | 18 em 16 ms |
| Recriação, mediana do ciclo completo | 824 ms | 557 ms |
| Recriação, mediana da etapa visual | 315 ms | 77 ms |
| Recriação, mediana da travessia | 60 ms | 48 ms |
| Recriação, mediana do índice de toque | 51 ms | < 1 ms |
| Recriação, cópias de textura | 288 por ciclo | 0 |

Na troca inicial, o [exportador](../platforms/godot/build2d.py) prepara faixas de até 16 cópias para texturas normais de cenas instanciáveis cuja raiz é TextureButton. A geração usa os pixels já redimensionados. Só há agrupamento de vizinhos consecutivos na ordem de desenho, na mesma linha e sem lacunas nem sobreposições. O atlas do Campo Minado passou de 348 × 27 para 384 × 51, com 20.376 bytes adicionais em RGB565. A otimização é opcional em função do espaço disponível no atlas, com limite adicional de 64 KiB e retorno ao atlas original se o PNG superar 128 KiB.

Quando o jogo recria um tabuleiro idêntico, a C3D confere posição, ordem e textura dos itens. Ela preserva os pixels e atualiza as referências de toque para os novos nós. O índice de linhas é refeito se mudar o alcance vertical dos controles. Um toque em andamento não é transferido ao substituto. Na S31, as duas capturas da grade difícil foram idênticas. Em relação à versão anterior, só o dígito dos segundos diferiu.

No ensaio `--mines` sem os contadores por textura, o ciclo da primeira troca caiu de 817 para 704 ms e a abertura de 109 casas passou de 404 para 397 ms. A bandeira levou 33 ms e o relógio 19 ms. A inicialização da árvore passou de 739 para 779 ms. Em uma recriação sem alterações visuais, a maior parte do tempo continua fora do desenho, incluindo a instanciação e a execução do código traduzido.

### Repetir na placa

```sh
.venv/bin/python tests/godot_profile.py build/compat/dist/mines.zip build/perfil-minas --mines
.venv/bin/python tests/godot_profile.py build/compat/dist/mines.zip build/perfil-arvore --lifecycle
.venv/bin/python tests/godot_profile.py build/compat/dist/mines.zip build/perfil-desenho --canvas
.venv/bin/python tests/godot_profile.py build/pong.zip build/perfil-pong --steps 4
.venv/bin/python tests/godot_profile.py build/jogos/kinematic_character.zip build/perfil-plataformas --steps 8
.venv/bin/python tests/godot_profile.py build/jogos/kinematic_character.zip build/tempo-real --realtime --frames 480
```

O gerador usa uma pasta nova e mantém o identificador do app. O pacote instrumentado substitui o jogo se for instalado no microSD. Guarde o ZIP jogável, use uma placa livre, evite pastas chamadas `native`, `.dev` e `_dev` no caminho de origem, instale a pasta completa com `celerctl apps install --sd --run`, espere aparecer o quadro de medições e capture com `celerctl screencap`. Ao terminar, reinstale a pasta do ZIP original. Este gerador usa armazenamento temporário em memória, descarta a persistência e encerra com dois dedos. O contador de passos registra só as passagens executadas. No Pong, uma vez estabilizados os contatos, não há callbacks de física nem corpos se movendo até o próximo `_process`. A média foi de 1,04 passagens por quadro. No jogo de plataformas foram oito.
