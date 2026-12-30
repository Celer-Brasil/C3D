# GDScript e árvore 2D e 3D em C++ na Guition S31

O perfil experimental **APP1** gera um aplicativo RISC-V a partir do projeto Godot. O pacote contém `app.json`, `main.clrn` e as licenças aplicáveis. A S31 executa a lógica, os nós, os sinais, as colisões de áreas e o desenho dentro do módulo. O sistema continua oferecendo Duktape aos aplicativos JavaScript.

## Exportar

Use o [ambiente da C3D](godot-projects.md), Godot 4.8, G++ com C++17, a toolchain RISC-V do CelerOS e o executável do [GDNC](https://github.com/anomaleigh/gdnc) com o singleton `GDNCCompiler`. A versão testada foi 1.0.0-rc6.6, baseada em Godot 4.8.stable.6b1d9928d. A representação intermediária textual depende da versão do compilador. O GDNC só é necessário na máquina de desenvolvimento.

```sh
export GDNC=/caminho/absoluto/para/gdnc
export CELEROS_ROOT="$(realpath ../CelerOS)"
.venv/bin/python platforms/godot/export.py caminho/do/jogo --native-app --check
.venv/bin/python platforms/godot/export.py caminho/do/jogo --native-app --preview
.venv/bin/python platforms/godot/export.py caminho/do/jogo --native-app --zip build/jogo.zip
```

Para indicar o compilador em uma chamada, use `--gdnc /caminho/para/gdnc` no lugar de `--native-app`. Com `--all build/saidas`, a opção afeta só o ZIP do CelerOS. No editor, atualize [addons/c3d](../examples/godot/addons/c3d) e marque `c3d/native_app` no preset **CelerOS S31** ou **Jogo em C++ (APP1)** no diálogo de exportação em lote. Use **Ferramentas** para indicar o GDNC local e **Salvar opções** para ativar o perfil também na prévia e na instalação pelo addon. Outra opção é definir `C3D_NATIVE_APP=1`. O relatório mostra o tamanho da imagem e o bloco contínuo necessário para carregar o módulo, incluindo os dados zerados e o alinhamento. Outros componentes do sistema também precisam de memória. O prefixo do aplicativo muda de G para N, mantendo separadas as instalações.

Use apenas projetos e módulos confiáveis. A importação pode executar código no PC e o perfil CLRN de bancada permite código privilegiado na placa. A opção está desligada no firmware padrão. Na raiz do CelerOS, com o ambiente do ESP-IDF ativado, este foi o perfil testado.

```sh
idf.py -B build-s31-app1 -DIDF_TARGET=esp32s31 -DCELEROS_BOARD=guition-s31 \
  -DSDKCONFIG="$PWD/build-s31-app1/sdkconfig" \
  -DSDKCONFIG_DEFAULTS='sdkconfig.defaults;boards/guition-s31/sdkconfig.defaults;boards/guition-s31/sdkconfig.jobs;boards/guition-s31/sdkconfig.clrn;boards/guition-s31/sdkconfig.app' build
```

Após instalar o firmware compatível, confira a placa com `python3 ../CelerOS/tools/celerctl.py devices -l` a partir da C3D. Use `--native-app --deploy PORTA` no exportador para sincronizar o aplicativo completo no microSD e abrir o jogo. Dois dedos encerram o aplicativo. O perfil suporta um toque de jogo por vez. No Campo Minado, mantenha pressionado para marcar uma bandeira. Para Pong, use as duas colunas de ações.

```sh
.venv/bin/python platforms/godot/export.py build/compat/physics/2d/pong \
  --native-app --zip build/pong.zip \
  --touch left_move_up,left_move_down:right_move_up,right_move_down
```

## Modo compacto para 3D

No painel de exportação do projeto, selecione **Jogo em C++ (APP1)** e **Modo compacto**. O editor grava `"compact_runtime": true` em `c3d.export.json` e conserva as opções de instâncias e reciclagem. No terminal, `C3D_APP_COMPACT=1` ativa o mesmo perfil e `C3D_APP_COMPACT=0` força o padrão.

A otimização durante a ligação (LTO) inclui o C++ do jogo, o rasterizador e o Bullet. A compilação leva mais tempo. A verificação do limite de 4.096 bytes de pilha da função de penetração EPA usa o relatório final do GCC, pois a função pode ser incorporada pelo chamador.

Em cenas com armazenamento esparso, mais de 192 posições de nó e mais de 48 entradas no índice de propriedades, o modo compacto usa 16 listas curtas por nó. A chave de cada entrada distingue as propriedades que caem na mesma lista. O valor permanece no mesmo endereço até a destruição do nó. No Archipel com 564 posições, a alteração reduziu a BSS de 3.622.032 para 3.515.232 bytes. A reserva do Bullet continuou em 1.360 KiB.

| Reserva | APP1 3D padrão | Modo compacto |
| --- | ---: | ---: |
| Valores por banco de arrays e dicionários | 1.536 | 384 |
| Textos longos simultâneos | 8 | 2 |
| Valores de propriedades no conjunto compartilhado, acima de 192 nós | 10 por nó | 9 por nó |

A quantidade de propriedades por nó individual pode ultrapassar a média. Os limites são do conjunto inteiro. Teste a cena de maior carga, inclusive rajadas de instâncias, diálogos e trocas de cena. O modo compacto é opcional. Se as coleções ou os textos ultrapassarem essas reservas, desative-o ou ajuste o projeto.

Em ambos os perfis o gerador passa operandos por referência, compartilha metadados espaciais idênticos e dimensiona o espaço temporário pelo maior quadro de função e o limite de 16 chamadas aninhadas. Os limites do CelerOS permanecem em 512 KiB para o arquivo e 4 MiB para imagem e BSS.

## Recursos 3D no microSD

Para separar dados do código em projetos APP1 3D, marque **Carregar recursos 3D do microSD** no diálogo de exportação em lote ou salve `"sd_assets": true` em `c3d.export.json`. A opção exige o SDK e o firmware de bancada com `CELER_APP_ASSETS_V1`. Um firmware APP1 anterior encerra o pacote novo com código 101. Para voltar ao formato de arquivo único do módulo, desmarque a opção ou use `C3D_APP_SD_ASSETS=0`. Os pacotes anteriores continuam funcionando no firmware novo. PC e Android continuam usando o fluxo de exportação do Godot.

```sh
.venv/bin/python tests/godot_archipel.py --touch-ui --sd-assets --all build/archipel/cartao
.venv/bin/python -m unittest tests.godot_sd_assets tests.godot_options tests.godot_spatial tests.godot_deflate
```

O [exportador](../platforms/godot/aot/spatial.py) grava os blocos comprimidos de malhas, atlas, animação, vértices de colisão, grandes tabelas de colisores e máscaras da interface em `assets.bin`. Se ultrapassar 128 KiB, continua em `assets1.bin`. Os dois arquivos compartilham o limite de 256 KiB dos recursos com as licenças e os outros arquivos comuns do pacote. O verificador do CelerOS confere o total. Copie o pacote completo. O código, as definições dos nós e os descritores dos blocos permanecem no módulo.

Cada descritor registra posição, quantidade de bytes e CRC32. A abertura do nível lê um bloco por vez, confere a integridade e descomprime no destino final. O firmware libera a memória temporária ao ler o bloco seguinte ou ao terminar o quadro. O carregamento requer espaço na PSRAM para o maior bloco comprimido, além da imagem e dos dados permanentes já reservados na BSS. Uma mudança de cena pode reler os blocos espaciais. O desenho e os passos da física não consultam o cartão. O [replay do Archipel](../tests/fixtures/platformer_archipel/replay.cpp) verifica esse comportamento durante as 73 coletas.

## Usar os dois núcleos da S31

Nos projetos 3D, a C3D solicita o segundo núcleo por padrão. O exportador marca o cabeçalho APP1 com `JOB1` no deslocamento 124. Com o SDK atualizado e `CONFIG_CELEROS_NATIVE_JOBS=y`, o CelerOS oferece as funções de disparo e espera no fim de `CelerAppFrameJobs`. A estrutura original mantém o mesmo tamanho. O módulo verifica `bytes` e os dois ponteiros antes de usar a extensão. Um firmware APP1 anterior, a falta de memória para o auxiliar ou uma recusa de tarefa resultam em execução local. Para exportar sem solicitar o auxiliar, defina `C3D_APP_JOBS=0` no ambiente do exportador.

O segundo núcleo processa parte da geometria e faixas alternadas do rasterizador. Nas escalas 4 e 8, também pode ampliar metade das linhas se a área alterada atingir 131.072 pixels de saída. Os dois núcleos terminam cada etapa antes da próxima. O restante da composição, a árvore e a física continuam na tarefa principal. O auxiliar nunca recebe o painel físico.

Com `C3D_PROFILE=1`, compare `frames` em `APP1 split` com `dual` e `expanded` em `APP1 raster` da mesma janela. O primeiro contador do raster informa quantas pinturas usaram o auxiliar. O segundo conta ampliações divididas. Os campos com sufixo `_kcy` são milhares de ciclos de CPU por quadro, medidos no núcleo principal. Consulte a [medição com 16 cubos](godot-rigidbody.md#desenho-em-dois-núcleos).

## O que é compilado

1. O importador carrega as cenas e recursos em uma cópia temporária do projeto. [extract.gd](../platforms/godot/aot/extract.gd) lê a representação intermediária de cada script com GDNC.
2. [ir.py](../platforms/godot/aot/ir.py) emite funções C++ com fluxo de controle, variáveis, chamadas e operações sobre valores. A recursão direta usa uma pilha explícita, importante ao revelar regiões grandes do Campo Minado.
3. [O gerador](../platforms/godot/aot/__init__.py) emite protótipos de cenas, criação dos nós, propriedades, autoloads, conexões e atlas RGB565 comprimido por sequências. A prévia executa o C++ no PC. Para 2D o SDK compila a mesma unidade para a S31 com `build_core.py --app --target esp32s31 --compact core_app`.
4. O CelerOS identifica `main.clrn` antes de criar o heap JavaScript. A cada quadro, entrega tempo, toque, armazenamento e framebuffer. O módulo devolve o retângulo que precisa de atualização. O sistema apresenta o resultado.

Para inspecionar a tradução, defina `C3D_AOT_INSPECT` com o caminho absoluto de uma pasta **nova**. Ela recebe `app.cpp`, `symbols.json` e, em 3D, `behaviors.inc` e `model.inc`. O ZIP continua contendo só os arquivos de execução e licença. Use `C3D_AOT_SEED=59` para repetir o teste. Sem a variável, cada abertura usa o relógio do sistema como origem da semente.

### Caminhos e instâncias de cena

Marque **Acessar como nome único** no editor para consultar um nó por `%Score`. O exportador registra a distância até o proprietário de cada nó. Na montagem, o APP1 resolve essa distância para a instância em uso. A busca considera primeiro os nomes pertencentes ao nó consultado e depois os de seu proprietário. Assim, duas cópias de um painel podem ter cada uma seu próprio `%Score`. Um mapa de bits seleciona os candidatos à busca sem ler todas as propriedades da árvore.

O perfil aceita segmentos únicos no meio de caminhos relativos, como `Right/%Score` e `%Left/%Score/Caption`. Se o caminho for opcional, use `get_node_or_null()` ou `has_node()`. A ausência de um nó solicitado por `get_node()` continua gerando erro. A árvore também expõe `get_parent()`, `get_child_count()`, `is_ancestor_of()`, `is_inside_tree()` e `is_queued_for_deletion()`. A raiz da cena exportada não tem um Viewport pai acessível. Caminhos absolutos pela raiz do motor, nós internos criados pelo Godot e alterações arbitrárias da propriedade `owner` não estão cobertos.

O [teste de nomes](../tests/fixtures/names/main.gd) compara 27 leituras com o Godot, incluindo a retirada e a reinserção de uma cena. `queue_free()` marca o nó para remoção e a consulta ainda funciona nesse quadro. O teste C++ confere a busca após a remoção, inclusive quando a posição do nó é reutilizada.

## Cena 3D com Bullet

Quando todas as cenas, autoloads e tipos instanciáveis contêm apenas nós sem interface 2D, o compilador omite a passagem de layout e desenho de Control. O toque dos botões virtuais, as partículas e os Label3D continuam ativos. Um Control sob um nó 3D já é suficiente para manter a passagem completa. O replay de Patrol verifica esse caso e o de Sentinel verifica a versão sem controles 2D.

Instale também as [dependências de física](godot-physics.md). O [exportador espacial](../platforms/godot/aot/spatial.py) liga a árvore, o código de jogo, Bullet e o rasterizador da C3D em um único CLRN. Por padrão, malhas, vértices compartilhados das colisões e atlas de interface de quatro bits ficam no módulo. A opção [recursos 3D no microSD](#recursos-3d-no-microsd) separa os blocos comprimidos. A placa descompacta os dados em memória. A física usa os passos fixos do projeto e chamadas diretas a `core_world`. Quando o IR indica que só `_process` lê `is_colliding`, os raios são atualizados no último passo de cada quadro. Uma consulta em outro método mantém a atualização por passo.

A opção de ambiente `C3D_APP_COMPRESSION` aceita `auto`, `deflate` ou `lz4` no APP1 3D. No padrão `auto`, a C3D escolhe DEFLATE quando só a economia na geometria já ultrapassa 2.304 bytes. O aplicativo incorpora um único descompactador para malhas, atlas, vértices e máscaras. O DEFLATE usa tabelas estáticas de 1.536 bytes e escreve diretamente nos buffers finais na abertura. Durante a partida o desenho lê os mesmos dados já expandidos.

A linha `APP1 · main.clrn` informa quanto espaço ainda cabe no arquivo de 512 KiB. Essa conta inclui cabeçalho, imagem e relocações. O bloco contíguo de memória necessário na S31 aparece em separado. Para testar a leitura de blocos fixos, dinâmicos, literais e truncados no PC, execute `.venv/bin/python -m unittest tests.godot_deflate tests.godot_spatial`.

O perfil aceita uma pista ou outro nível fixo com menus, até 640 nós vivos, 256 conexões, 32 malhas permanentes, 256 corpos e 32 formas por corpo, dentro dos limites de memória. Um [GridMap estático grande](godot-gridmap.md) pode usar mais formas e dividir a geometria em setores. Nesse caso, há espaço para até 31 outras malhas. Suporta parte de Vector3, Camera3D, MeshInstance3D, StaticBody3D, RigidBody3D, CharacterBody3D, Area3D, RayCast3D e ShapeCast3D. Em CharacterBody3D, a varredura usa a margem, o limite de deslizamentos e a direção vertical da cena. Plataformas com translação podem transportar o personagem e transferir velocidade ao sair. O suporte a plataformas giratórias e à API de contatos ainda é parcial. Veja [Cubio](godot-cubio.md) para GridMap estático, câmera de acompanhamento, botões combinados e ajuste da cadência da física. A árvore tem cobertura parcial de transformações, contatos e propriedades. Veja [temas, fontes e botões](godot-ui.md) e [instâncias dinâmicas de RigidBody3D](godot-rigidbody.md). O módulo do jogo não reproduz áudio. A imagem tem teto de 512 KiB e o total com BSS tem teto de 4 MiB.

Em `AnimationPlayer`, use trilhas de propriedade de tipo `Vector3` para animar `position` ou `rotation` de um `MeshInstance3D` visível. A C3D identifica a malha na exportação e preserva o pivô local. A ordem de rotação deve ser YXZ. A escala da malha fica gravada na geometria. Essa modalidade exclui malhas com pele e malhas ligadas a corpos dinâmicos. O exemplo [Archipel](godot-archipel.md#giro-das-moedas-no-animationplayer) combina reprodução automática em laço e troca de animação por sinal de colisão.

Use `C3D_APP_SCALE=2` (padrão) para desenhar em 512 × 300 e `C3D_APP_SCALE=4` para 256 × 150. Os fatores 6 e 8 também estão disponíveis. Os controles são compostos na tela de 1024 × 600. Consulte a [partida de PinPal Bowling](godot-bowling.md) para instalar, medir e testar.

O parâmetro `C3D_APP_NODES` dimensiona a reserva de nós vivos da versão 3D entre 1 e 640. Sem opção explícita, a reserva começa em 192 e cresce para a maior cena com autoloads e instâncias rígidas previstas. O exportador valida o tamanho de cada cena somado aos autoloads. Reserve também espaço para objetos construídos por scripts e instâncias em tempo de execução. O erro 23 indica que a árvore esgotou a reserva. Esse ajuste não altera o limite das chamadas recursivas nem o perfil 2D.

Acima de 192 nós, a árvore 3D usa uma reserva compartilhada de dez valores por nó de capacidade. Cada propriedade acessada usa um índice de 16 bits e pode consumir um valor dessa reserva. Um nó pode usar mais de dez valores se houver espaço livre. O erro 101 indica esgotamento dessa reserva. A liberação de um nó devolve as posições à lista livre. A quantidade de nós continua sujeita aos limites de strings, conexões e memória do aplicativo. Veja [Archipel](godot-archipel.md) para uma cena com 456 nós, 73 moedas e geometria compartilhada.

A opção `C3D_APP_BULLET_KIB` seleciona a reserva de memória do Bullet no aplicativo 3D, entre 512 e 1.536 KiB. O padrão continua em 1.536 KiB. O campo `peak` do perfil registra bytes solicitados simultaneamente, sem contar alinhamento, metadados ou fragmentação do alocador. Use uma margem e teste as fases mais carregadas antes de reduzir a reserva. Se o alocador se esgotar, o aplicativo precisa ser reaberto. A opção só afeta o módulo APP1 exportado.

No fator 2, o APP1 acompanha as mudanças da câmera, das transformações quantizadas e da visibilidade das malhas. Quando uma peça se move, a C3D redesenha as faixas de oito linhas da tela que cobrem a posição antiga, a nova e a região alterada pelos controles. Isso recompõe o fundo de textos e painéis translúcidos. Se apenas a interface mudar, o renderizador reaproveita a projeção. Se nada mudar, pula a pintura e mantém o processamento da árvore e a simulação. Mudanças de câmera, animações de malha, malhas com pai ou falta de espaço para geometria ou texturas exigem o quadro completo. Use `C3D_APP_RETAIN_STRIPS=0` para forçar a referência.

Com `C3D_APP_FAST_PAINT=1`, o GCC para RISC-V usa `-O3` na pintura das faixas. Em módulos compilados com `-Os`, usa também `-O2` na iluminação, na projeção e no percurso das malhas. A conversão para ponto fixo em `addTri` mantém `-Os` para preservar o arredondamento. O rasterizador descarta as faixas das extremidades do triângulo quando ambas as arestas ficam fora da tela do mesmo lado em todas as linhas. O teste de [PinPal](godot-bowling.md) ativa essa opção por padrão.

Se o módulo ultrapassar 512 KiB, o exportador tenta novamente sem as otimizações adicionais de geometria. Isso dá prioridade ao índice de colisão convexa e mantém a pintura rápida. Se ainda ultrapassar o limite e `C3D_HULL_INDEX` estiver em modo automático, há uma última tentativa sem o índice.

Ao gerar C++, a C3D também agrupa definições de nós idênticas quando a tabela de índices compensa o espaço ocupado. Instâncias, propriedades mutáveis e vínculos físicos conservam seus índices individuais.

Nos fatores 4 e 8, a C3D guarda os dois últimos quadros 3D em RGB565 antes de aplicar a interface. Compara os pixels da cena, inclui as regiões alteradas por controles e restaura o fundo antes de misturar as transparências. O APP1 envia ao sistema somente o retângulo necessário. Se a imagem permanecer igual, os scripts, a física e a renderização continuam e o painel conserva o quadro anterior. O custo adicional dos dois quadros é de 150 KiB no fator 4 e 37,5 KiB no fator 8. Os fatores 2 e 6 continuam com expansão direta da cena.

Com `C3D_PROFILE=1`, a linha `APP1 fps_x100` informa ciclos de jogo por segundo e `hz_x100` informa passos de física por segundo, ambos multiplicados por 100. A linha `APP1 split` detalha as médias em microssegundos por ciclo para enviar propriedades ao Bullet (`push`), consultar sondas (`query`) e ler os corpos (`pull`). Em cada janela, `painted` conta os ciclos que solicitaram apresentação, `partial` é o subconjunto com retângulo menor que a tela e `frames` inclui também os ciclos sem mudança visual. `ms` identifica o início da janela para remover duplicações de leituras consecutivas do log.

Para comparar o personagem de SpaceLab com a execução do Godot, use `.venv/bin/python tests/godot_character.py`. O teste gera o binário da placa e executa a unidade C++ no PC. Em 3 segundos a 90 Hz, coleta seis amostras em cada cadência simulada de 30 e 90 FPS. Verifica a altura da bola e do personagem com tolerâncias de 8 cm e 1 cm, a detecção do chão, o raio e os sinais da área. A cena usa a camada de colisão 32.

## Temas e iluminação

O importador resolve os estilos no Godot. Configure o recurso `Theme` ou as substituições de tema no Inspetor. O caminho nativo lê de `StyleBoxFlat` a cor de fundo, as bordas, os raios por canto, a suavização e a sombra (`shadow_color`, `shadow_size`, `shadow_offset`). A sombra usa uma transição linear em RGB565. Mudar o estado de um botão invalida a área de pintura dos dois estilos, preservando a área de toque. O código de sombra só entra em pacotes que a utilizam. Para comparar a cena de referência com o Godot, execute `.venv/bin/python tests/godot_theme.py build/tema` com uma sessão gráfica.

### Barras de progresso

Para uma barra de vida ou energia, crie um `ProgressBar`. No tema do controle ou de um ancestral, configure `background` e `fill` como `StyleBoxFlat` ou `StyleBoxEmpty`. O texto usa a fonte, o tamanho, a cor e o contorno resolvidos pelo Godot. O percentual aparece no centro quando `show_percentage` está ligado. Os quatro valores de `fill_mode` permitem preencher a partir da esquerda, da direita, de cima ou de baixo.

A [cena Maré Alta](../tests/fixtures/theme) define o intervalo de 10 a 90, com passo 2. Ao tocar em **Mostrar rota** e **Zarpar**, o script faz `$Distance.ratio = 0.25`. A barra exibe 25% e `value` passa a 30. As alterações de valor, direção e visibilidade do percentual invalidam a área da barra, incluindo a sombra. O gerador só inclui o código específico em projetos que usam esse controle.

O perfil cobre intervalos lineares determinados, com limites, sem página e com arredondamento pelo passo. Barras indeterminadas, exponenciais ou com `rounded` ligado geram diagnóstico na importação. A porcentagem usa algarismos decimais e o símbolo %. Para camadas de imagem em 2D ou 3D, use o [TextureProgressBar](godot-ui.md#medidores-com-textureprogressbar).

### Texto e rolagem

Em `Label` com fonte proporcional, ajuste `autowrap_mode` no Inspetor ou via script. APP1 mede a largura disponível após a distribuição das colunas e das margens. A quebra por caracteres avança por ponto de código UTF-8. A quebra por palavras usa espaços e hífens, com divisão de palavras mais largas que a coluna no modo inteligente. O texto respeita quebras explícitas, inclusive linhas vazias no fim. `get_line_count()` devolve a quantidade de linhas calculada. A C3D ainda não cobre todas as regras de escrita bidirecional, ligaduras ou agrupamento de caracteres do TextServer.

Use `ScrollContainer` com um `Label` filho, expansão horizontal e rolagem horizontal desativada para créditos e textos longos. O tema de `VScrollBar` e `HScrollBar` fornece os estilos `scroll`, `grabber` e `grabber_pressed`. Ajuste a largura pelo estilo do trilho. Arraste o conteúdo ou o indicador, ou toque na parte livre do trilho para avançar uma página. Os estilos nativos usam caixas planas. As barras internas não são nós acessíveis a scripts.

A C3D guarda as primeiras 128 linhas do parágrafo mais recente para reutilizar as quebras ao rolar. O restante é calculado sob demanda. Projetos 3D e projetos 2D com a quebra automática habilitada dispõem de oito espaços de até 6.143 bytes UTF-8 cada para textos longos. Textos curtos usam o armazenamento comum. A cena [flow](../tests/fixtures/flow) compara a altura, a largura, a quantidade de linhas e a rolagem com uma execução do Godot. O teste C++ também percorre um texto de 161 linhas.

### Luzes na cena 3D

Em cenas APP1 com iluminação, até 32 fontes de tipo `DirectionalLight3D`, `OmniLight3D` ou `SpotLight3D` podem contribuir por vértice. Use `visible`, `light_energy` e `shadow_enabled` no script. A visibilidade dos ancestrais também conta. Alterar a intensidade efetiva recalcula a iluminação estática uma vez antes do desenho. A direção, a cor e o cone são definidos na exportação. Luzes omni podem acompanhar um corpo rígido e variar o alcance pela animação. `C3D_APP_LIGHTS=0` seleciona o caminho anterior de seis luzes, sem as propriedades nativas adicionais.

O cone de `SpotLight3D` segue a atenuação angular do Inspetor. Para cores sólidas, `WorldEnvironment` com mapeamento tonal Filmic ou Reinhardt gera uma tabela de 1 KiB a partir do ponto branco. Superfícies estáticas com um único material dielétrico de cor sólida podem receber um reflexo GGX por vértice. A C3D guarda a direção da fonte dominante e recalcula o brilho quando a câmera muda. É uma aproximação sem mapas de rugosidade ou metalicidade.

Para iluminar grandes retângulos planos e isolados, o exportador pode subdividir a malha visual perto de luzes locais. Acrescenta até 384 triângulos, respeitando a folga do orçamento de geometria após a redução de detalhes. A colisão permanece intacta. Se o pacote estiver perto do limite de 512 KiB, defina `C3D_APP_PANELS=0` para desativar a subdivisão.

O rasterizador aproxima a exposição da câmera do ambiente e o verniz de materiais em malhas móveis de superfície única. As sombras de contato usam a profundidade visível e uma esfera por objeto rígido elegível, com direção ponderada pelas luzes. Objetos muito finos e sombras longas ou distantes podem ficar sem sombra. O resultado difere dos mapas de sombras, materiais e pós-processamento do Godot.

## Efeitos de projéteis

O [teste do Archipel](godot-archipel.md#projétil-original) usa uma cena instanciável com um `RigidBody3D` e três filhos visuais. Cada instância pode ter o próprio rastro, tamanho e alcance de luz. Há suporte aos seguintes casos.

* `MeshInstance3D` diretamente sob o corpo, com escala inicial unitária e trilha de valor `scale` uniforme e não negativa. A escala visual preserva o pivô e a forma de colisão.
* `OmniLight3D` diretamente sob o corpo, com alcance controlado por `omni_range`. Cada cópia reserva uma das 32 luzes da cena. A curva de atenuação é amostrada até o alcance inicial. Para a melhor aproximação, use o maior alcance da animação como valor inicial.
* `CPUParticles3D` contínuo diretamente sob o corpo, com até 64 partículas, emissão pontual uniforme no espaço global, velocidade inicial zero e sem pré-processamento. A posição de nascimento é interpolada entre passos de física. Desligar `emitting` deixa as partículas existentes terminarem seu ciclo. Cada cópia reserva seu próprio histórico. O desenho usa máscaras de 16 × 16 sobre a imagem 3D. A esfera é aproximada por um disco e o rastro pode aparecer à frente de objetos que deveriam ocultá-lo.

## Veículos 3D

O [teste com Truck Town](godot-truck-town.md) compara a minivan da demonstração oficial com o mesmo veículo exportado para APP1. Coloque cada `VehicleWheel3D` diretamente sob o `VehicleBody3D` e as malhas da roda como filhas dela. O exportador inclui o código de veículos do Bullet apenas quando encontra um chassi na cena. A montagem é fixa. Adicionar ou remover rodas durante a partida e instanciar veículos dinamicamente ficam fora do escopo atual.

Em um `StaticBody3D` fixo, a escala uniforme positiva do corpo e dos ancestrais é incorporada às formas, inclusive aos deslocamentos locais. O exportador divide malhas côncavas grandes em lotes de até 4.095 vértices sem cortar triângulos. Cada lote consome uma das 32 formas do corpo e mantém o índice original e a ligação com `CollisionShape3D.disabled`. O limite de memória do Bullet continua valendo para a soma das formas.

## Escopo e limites

- Implementa um subconjunto de GDScript e de CanvasItem. Inclui sinais, timers, instâncias, troca de cena, propriedades, arrays, lambdas com até uma captura, texto, sprites, controles e trilhas simples de modulação. Operações de IR e nós desconhecidos interrompem a exportação. A precisão numérica, o layout e a API de recursos têm diferenças em relação ao Godot.
- Usa inteiros e reais de 32 bits, até cinco parâmetros e 96 propriedades distintas. Em 2D há espaço para 1.200 nós e 1.536 conexões. A imagem e a memória estática juntas têm limite de 4 MiB. O armazenamento comum de strings aceita até 111 bytes por texto. O armazenamento atende ao caso de um arquivo de recorde por pacote com uma chave e um inteiro em JSON.
- O perfil incorpora [physics2d.cpp](../platforms/godot/physics2d.cpp) para até 30 áreas simultâneas com formas simples, camadas, máscaras e sinais de entrada e saída. Corpos dinâmicos Box2D, juntas e mundos mistos continuam fora de APP1. Veja [os demais perfis de física](godot-physics.md). Selecionar APP1 em uma cena incompatível não ativa automaticamente JavaScript.

## Reproduzir os testes

Use os checkouts locais nas revisões de [godot_projects.py](../tests/godot_projects.py) em `build/compat/mines` e `build/compat/snake`, e a demonstração oficial em `build/compat/physics/2d/pong` conforme [godot_physics.json](../tests/godot_physics.json). Preserve os arquivos de licença. Execute a partir da C3D com `GDNC` configurado.

```sh
.venv/bin/python tests/godot_aot.py --local build/compat
```

O teste inclui o [menu Maré Alta](godot-ui.md), exporta cada ZIP pela CLI, verifica o conteúdo e o cabeçalho APP1, compila a unidade gerada com AddressSanitizer e UndefinedBehaviorSanitizer e reproduz entradas no PC. Não acessa a placa.

Os tamanhos abaixo correspondem aos pacotes dos ensaios físicos originais, anteriores ao suporte a temas.

| Projeto | Scripts | Funções | main.clrn | Teste físico na S31 |
| --- | ---: | ---: | ---: | --- |
| [Campo Minado](https://github.com/Awfyboy/Minesweeper) | 3 | 30 | 165.428 B | Difícil, 40 minas, abertura de 109 casas e bandeira |
| [Snake](https://github.com/MCMLXXXV/godot-snake-game) | 10 | 60 | 83.780 B | Movimento, virada, pausa e retomada |
| [Pong](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/2d/pong) | 4 | 13 | 56.100 B | Bola em movimento e raquete por toque |

Na S31 com CelerOS 1.22, API 70, a primeira chamada do Campo Minado levou 105,503 ms, a troca para difícil 80,296 ms e a abertura 102,059 ms. São amostras individuais de `tick_us` com a semente 59. Incluem o desenho no framebuffer e terminam antes de `present()`. A medição anterior de Duktape incluía uma espera adicional. Para calcular o ganho de ponta a ponta é preciso usar os mesmos limites de medição, com várias repetições. O campo `nodes` do log indica o maior índice da arena, não a quantidade de nós ativos.

## Consultas de raio no espaço 3D

Um `RayCast3D` da cena mantém seu próprio resultado entre passos de física. Para consultar uma nova direção no mesmo passo, use `force_raycast_update()`. Esse método também funciona com o sensor desligado.

```gdscript
func _physics_process(_delta: float) -> void:
    var ray := $Pivot/Probe as RayCast3D
    ray.force_raycast_update()
    if ray.is_colliding():
        var collider := ray.get_collider()
        var point := ray.get_collision_point()
        var normal := ray.get_collision_normal()
```

O perfil também oferece `get_collider_rid()`, `get_collider_shape()` e `get_collision_face_index()`. Consulte o ponto e a normal depois de verificar `is_colliding()`. Quando o raio erra, os dois vetores conservam os últimos valores. Uma segunda consulta em outro sensor ou no espaço direto preserva o resultado do primeiro. A máscara e as opções de filtragem do sensor vêm da cena exportada.

O compilador seleciona a busca do contato mais próximo se encontrar um desses leitores de resultado no projeto. Quando os scripts só leem o booleano, o Bullet pode encerrar a busca no primeiro contato válido. Esse caminho dispensa o armazenamento de pontos e normais por sensor. O [teste de raios](../tests/godot_rays.py) compara o código nativo com o Godot em um cenário com um pivô móvel, uma área à frente de uma parede e um corpo com várias formas.

Para repetir a comparação e gerar um diagnóstico separado para a S31, execute o comando abaixo. O diagnóstico imprime `RAYLAB checks=120` e encerra após validar os 120 passos. O teste inclui a leitura de uma forma de índice 1, filtros com o bit mais alto da máscara ativo e consultas encadeadas.

```sh
.venv/bin/python tests/godot_rays.py --report build/raios.json --s31-replay build/raios.zip
```

Para consultar o espaço diretamente a partir de um Node3D de uma cena com Bullet, use o padrão abaixo.

```gdscript
func _physics_process(_delta: float) -> void:
    var origin := global_position
    var query := PhysicsRayQueryParameters3D.create(origin, origin + Vector3.DOWN * 4.0)
    var space := get_world_3d().direct_space_state
    var hit := space.intersect_ray(query)
    if not hit.is_empty():
        var point: Vector3 = hit.position
```

Se os parâmetros só servem para uma chamada, passe a criação diretamente à consulta.

```gdscript
var hit := space.intersect_ray(PhysicsRayQueryParameters3D.create(
    origin, origin + Vector3.DOWN * 4.0, 0x80000000, exclusions))
```

Quando a representação do GDNC confirma o uso imediato e o descarte dos parâmetros, o compilador chama a consulta nativa sem alocar o objeto temporário nem copiar a lista de exclusões. A lista é lida durante a chamada síncrona. O dicionário devolvido continua independente e pode ser guardado entre quadros. Consultas guardadas, alteradas ou reutilizadas mantêm a cópia privada da lista. O teste `tests/godot_rays.py` cobre os dois caminhos, inclusive máscaras com o bit mais alto ativo.

Também é possível obter o espaço por `PhysicsServer3D.space_get_direct_state(get_world_3d().get_space())`. O perfil representa um mundo 3D por vez. Use tipos explícitos ou inferidos para os parâmetros e o dicionário. Há suporte a `create()`, `new()`, `from`, `to`, `collision_mask`, `exclude`, `collide_with_bodies`, `collide_with_areas`, `hit_from_inside` e `hit_back_faces`. A lista de RIDs é copiada ao ler e atribuir `exclude`. Reatribua a lista depois de editá-la.

A consulta devolve um dicionário vazio se não houver colisão. Em caso de contato, a C3D copia `position`, `normal`, `collider`, `collider_id`, `rid`, `shape` e `face_index` antes da próxima consulta. Os identificadores pertencem à execução atual. A conversão inclui testes de tipo de nós, laços `while` com limite de execução e acesso por chave aos resultados tipados. As consultas diretas de forma e de ponto não fazem parte desta implementação. Consulte o [teste da câmera e dos filtros](godot-cubio.md#cubio-orbit-com-câmera-anticolisão-e-altímetro).

Para corpos rígidos, o APP1 passa os coeficientes de amortecimento linear e angular diretamente ao Bullet compilado com `BT_USE_OLD_DAMPING_METHOD`. A cada passo, o fator aplicado é `max(0, 1 - delta * coeficiente)`. O [teste de corpo rígido](../tests/godot_rigidbody.py) compara trajetórias com o Godot em duas taxas de apresentação.
