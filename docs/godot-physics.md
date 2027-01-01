# Física do Godot no C3D para a Guition S31

> A exportação atual da C3D para a S31 usa [APP1](godot-native-app.md). A árvore nativa integra Bullet para 3D. Projetos que exigem Box2D ainda não são aceitos. Para testar a versão atual, execute `.venv/bin/python tests/godot_character.py` e `.venv/bin/python tests/godot_arm.py`.

## Histórico da integração com a árvore ES5

As instruções e medições a seguir documentam a versão anterior do exportador.

O projeto continua usando nós, formas, máscaras, sinais e scripts do Godot. Ao exportar para a S31, o plugin reconhece as cenas com corpos rígidos e escolhe os módulos necessários. Os demais destinos continuam usando o runtime do Godot. **A compatibilidade ainda é parcial.**

## Experimentar

Com o addon ativo, abra **Projeto → Ferramentas → C3D - Exportar para PC, Android e CelerOS** e selecione **CelerOS S31**. O exportador usa os nós da cena para escolher os motores. A caixa **S31 · Física 2D nativa** é opcional e atende outro perfil, de personagens 2D sem corpos rígidos. Para compilar também a árvore e os scripts sem Duktape, escolha [Jogo em C++ (APP1)](godot-native-app.md). Esse perfil requer GDNC e aceita um subconjunto de cenas 2D ou 3D com Bullet. O relatório indica os motores e as configurações de tempo extraídas do projeto.

| Projeto para abrir no Godot | Motor no CelerOS | Frequência do projeto |
|---|---|---:|
| [RigidLab](../tests/fixtures/rigid2d/project.godot) | Box2D | 60 Hz |
| [SpaceLab](../tests/fixtures/rigid3d/project.godot) | Bullet | 90 Hz |
| [AdvancedLab](../tests/fixtures/advanced_physics/project.godot) | Box2D e Bullet com veículo e malha deformável | 60 Hz |
| [DualLab](../tests/fixtures/mixed_physics/project.godot) | Box2D e Bullet | 60 Hz |
| [CoupledLab](../tests/fixtures/coupled_physics/project.godot) | Box2D e Bullet com correntes e atrito | 60 Hz |
| [SupportLab](../tests/fixtures/support_physics/project.godot) | Box2D e Bullet com rampas, bordas, pilhas e impactos | 60 Hz |
| [BranchLab](../tests/fixtures/branch_physics/project.godot) | Box2D e Bullet com apoios múltiplos, recriação de corpos e impactos profundos | 60 Hz |

Os exemplos usam somente recursos do Godot. A CLI ativa o addon numa cópia temporária. Para testar pelo editor, siga a [instalação do plugin](../examples/godot/README.md).

Use o [ambiente de exportação](godot-projects.md) com Godot 4.8, Git, Node com cabeçalhos N-API, g++, Python com Pillow e NumPy, o SDK nativo do CelerOS e a ferramenta RISC-V da Espressif. O SDK é procurado em `../CelerOS` ou `CELEROS_ROOT`. Ajuste `NODE_INCLUDE` se os cabeçalhos não estiverem em `/usr/include/node`. A primeira compilação baixa revisões específicas via Git. As seguintes reutilizam o cache em `build/dynamics`.

```bash
.venv/bin/python platforms/godot/export.py tests/fixtures/rigid2d --zip build/rigid2d.zip
.venv/bin/python platforms/godot/export.py tests/fixtures/rigid3d --zip build/rigid3d.zip
.venv/bin/python platforms/godot/export.py tests/fixtures/mixed_physics --zip build/mixed_physics.zip
.venv/bin/python tests/godot_dynamics.py
```

Em [DualLab](../tests/fixtures/mixed_physics/world.gd), a bola verde atravessa uma Area2D e aciona a porta com uma dobradiça 3D. A ligação entre os dois mundos é um sinal comum do Godot. Os corpos em dimensões diferentes não se tocam.

## Escolha e orçamento

| Candidato | Resultado local |
|---|---|
| [Box2D 2.4.1](https://github.com/erincatto/box2d/tree/v2.4.1) | C++ com interfaces de alocação substituíveis. Executou contatos, sensores e impulsos na S31. |
| [Bullet 3.25](https://github.com/bulletphysics/bullet3/tree/3.25) | O subconjunto Bullet Dynamics, Collision e LinearMath coube no CLRN e executou os testes de corpos, personagem e dobradiça. |
| [Jolt 5.3.0](https://github.com/jrouwe/JoltPhysics/tree/v5.3.0) | O teste de compilação sem SO parou na seleção de plataforma e em `alloca`. Não houve medição de desempenho do Jolt. |

O [compilador](../platforms/godot/dynamics/build_native.py) fixa os commits, gera as adaptações em cache e empacota as licenças em `scenes.js`. A prévia carrega a implementação C++ pelo Node. O módulo da S31 usa ponto flutuante simples, uma arena própria e funções matemáticas para RV32F. A ponte usa Q16.16 para a leitura dos estados. No perfil GodotPhysics3D, a escrita de gravidade, amortecimento e atrito também admite Q8.24 e Q4.28 conforme a magnitude. A etiqueta ocupa os bits superiores do comando de escrita e dispensa chamadas adicionais. Em 2D, 100 pixels equivalem a um metro dentro do Box2D. O 3D usa metros e o eixo Y do Godot como vertical.

| Conteúdo de world.bin | Imagem em bytes | BSS em bytes | Relocações |
|---|---:|---:|---:|
| Box2D | 83.780 | 880.960 | 208 |
| Bullet | 270.732 | 1.696.912 | 1.117 |
| Ambos | 473.132 | 2.226.328 | 1.295 |
| Ambos com veículo | 473.040 | 2.227.032 | 1.309 |
| Ambos com malha deformável | 473.084 | 2.226.328 | 1.301 |
| Ambos com veículo e malha deformável | 472.864 | 2.227.032 | 1.315 |

Por padrão o compilador usa `-Os` com uma biblioteca. Com as duas, usa `-O2` nos solvers e mantém a ponte e parte da inicialização do Box2D em `-Os`. Para comparar, defina `C3D_DYNAMICS_OPT=s` para priorizar tamanho ou `C3D_DYNAMICS_OPT=2` para estender `-O2` à ponte e a essas rotinas do Box2D. A imagem exclui cabeçalho e tabela de relocações. A BSS inclui as arenas. Some o heap do interpretador, dados do app, atlas, modelos e renderizador. A tabela de corpos reserva 1.024 entradas compartilhadas. A capacidade real depende da cena e da memória disponível. Falha de alocação no solver encerra o módulo até ser descarregado.

## Execução e otimizações

- A árvore mantém a frequência e o máximo de passos por quadro do projeto. Os testes usam 60 e 90 Hz, inclusive simulando uma apresentação a 30 FPS. Um atraso grande ainda pode consumir o limite de passos e atrasar o jogo.
- Box2D e Bullet compartilham um único `world.bin`, com espaços e alocadores independentes. A cena mista reserva 512 KiB para as alocações internas do Box2D e 1.536 KiB para Bullet e a ponte. O segundo slot CLRN recebe `c3d.bin`. O CelerOS 1.22.0, API 70, já fornece os dois slots e o worker de vídeo no perfil CLRN.
- No perfil de instalação no SD usado nestes ensaios (`C3D_S31_IMAGE_KIB=1024`), o orçamento é de **1 MiB** para os arquivos nativos somados, incluindo cabeçalhos e relocações. O [teste de física avançada](../tests/advanced_physics.py) verifica também as variantes com apenas veículos ou apenas malhas deformáveis. A Loja conserva o teto de 512 KiB. Consulte os [limites do carregador](godot-native-app.md#limites-do-carregador).
- O renderizador distribui geometria e faixas entre os dois núcleos. O [caminho XespV](../core/rgb565.inc) usa o hart 1 para expandir RGB565 em 2× e 4×. Confere alinhamento, região de memória e os pixels contra a conversão escalar. O outro núcleo usa código escalar. A [ficha técnica da Espressif](https://documentation.espressif.com/esp32-s31_datasheet_en.pdf#page=5) especifica SIMD em apenas um núcleo.
- O primeiro quadro grava o fundo com profundidade para câmeras fixas elegíveis. São 600 KiB adicionais. Os comandos do canvas são compostos depois que os pintores terminam e antes da troca dos buffers. Há até 512 comandos por quadro, contando cada glifo do atlas.
- A ponte lê apenas componentes alterados em Q16.16. O exportador evita consultar os campos de cada corpo quando não encontra scripts, animações ou controladores que possam alterar a pose ou as propriedades físicas. A simulação continua executando os passos e os sinais.
- O solver EPA de Bullet exigia 19.152 bytes de pilha no RV32. Seu espaço temporário reutilizável passou para a BSS e o compilador registrou 624 bytes para essa função. Em firmwares anteriores, a pilha do worker de vídeo podia cair na LP RAM. O autoteste vetorial usa a memória privada de cada pintor. As duas correções foram verificadas na placa após reinicializações durante os testes.

## Perfil opcional de jogos no CelerOS

O módulo misto solicita trabalho paralelo com `CIO1` e `JOB1`. O firmware de bancada compila com `boards/guition-s31/sdkconfig.jobs` antes de `boards/guition-s31/sdkconfig.clrn`, em diretório próprio. Consulte `tools/native/README.md` no CelerOS. O perfil CLRN dá permissão de execução à PSRAM e requer aplicativos e cartões confiáveis. Uma OTA comum pode desativar o carregador. A API 70 sozinha não garante a presença de `System.nativeLoad`.

Com os dois mundos ativos, o módulo envia o passo do Box2D ao outro núcleo enquanto o chamador avança o Bullet. Faz a junção antes de sincronizar as poses e disparar os sinais. A tarefa auxiliar só existe entre a primeira solicitação bem-sucedida e a liberação do módulo, com 12 KiB de pilha. Caso o firmware CLRN anterior recuse a chamada ou não haja recursos, os passos acontecem em sequência. Projetos com apenas um motor dispensam essa extensão.

A opção `CONFIG_CELEROS_NATIVE_JOBS` vem desligada. Em uma compilação comparativa do objeto `JsNative.cpp` com o mesmo toolchain e flags, a referência e a versão desligada mediram 21.897 bytes de texto, 4 de dados e 536 de BSS. Com a opção ligada, `JsNative.cpp` mediu 21.975 de texto, com os mesmos dados e BSS. O teste de `Board.cpp` com a opção desligada gerou objeto idêntico à referência, com 17.936 bytes de texto, 36 de dados e 3.009 de BSS. Os objetos de `JsNative.cpp` coincidem em tamanho de seção, mas não byte a byte. A extensão de apresentação acrescentou 288 bytes à imagem de jogos já equipada com JOB1. O restante da física é carregado pelo app.

### Contatos do Bullet

No perfil JOB1 da S31, o carregador pede RAM interna com capacidade DMA para as pilhas dos trabalhadores de física e vídeo. Essa combinação exclui a RAM LP e permite usar a reserva de RAM interna do ESP-IDF. Em caso de falha, o módulo resolve o trabalho no núcleo chamador. O alocador, o relógio do jogo e a precisão dos impulsos continuam iguais.

O [solver de contatos](../platforms/godot/dynamics/contacts.h) conserva a preparação do Bullet, a correção de penetração, os impulsos do passo anterior e a escrita dos resultados. A especialização exige um corpo dinâmico por grupo de até quatro contatos consecutivos com a parte fixa. Verifica todos os grupos antes de executar. Cada grupo mantém a ordem original das normais e depois do atrito em cada iteração. As juntas independentes ficam com o Bullet. Um contato entre corpos dinâmicos, uma junta que compartilhe o corpo, atrito de rolamento ou um modo incompatível devolve o lote inteiro ao solver original.

Em cenas mistas, quando a primeira metade tem pelo menos 12 contatos, o chamador aguarda o Box2D e divide o lote numa fronteira entre corpos. O segundo núcleo não aloca memória nem executa JS. As tarefas se encontram antes da escrita dos resultados. O hart 1 carrega três vetores de 128 bits por linha alinhada com XespV. A conta dos impulsos continua em FP32 nos dois núcleos. O contador SIMD soma linhas normais e de atrito, enquanto o contador do segundo núcleo conta pontos.

A opção `--stock-contacts` mantém a mesma imagem e seleciona as iterações originais. `--detail` mostra médias por passo em microssegundos a 320 MHz. Detecção e resolução estão incluídas no tempo do Bullet. As iterações fazem parte da resolução. Os valores de Box2D e Bullet se sobrepõem. Para comparar estados na placa, execute `.venv/bin/python tests/physics_s31.py --verify-contacts` e instale a pasta gerada. O teste compara 13 componentes de 24 corpos em 12 instantes e exige atividade nos dois núcleos e no SIMD.

### Suporte convexo e sensores no APP1

Na compilação RV32F com `-Os`, o [percurso dos vértices](../platforms/godot/dynamics/hull_support.h) processa quatro produtos escalares de cada vez. A direção fica em registradores e as operações FMA seguem a ordem observada no código original da S31. O primeiro máximo vence os empates. A geometria convexa, o número de iterações de contato e o passo do Bullet continuam os mesmos. Use `C3D_HULL_SCAN=0` para a implementação de referência ou `1` para ativar a substituição na unidade gerada. A fonte baixada do Bullet permanece intacta.

O [índice de suporte](../platforms/godot/aot/hull_index.py) agrupa as direções em 96 células. Para eliminar um vértice de uma célula, outro precisa superá-lo nos quatro cantos, com uma margem para arredondamento de ponto flutuante. A lista de candidatos mantém a ordem original. Direções nulas, extremas e formas sem índice usam a varredura completa. A tabela é compartilhada por instâncias do mesmo conjunto de vértices. A exportação considera formas imutáveis de 48 a 4.096 pontos, exige pelo menos 50% de redução média de candidatos e reserva até 12 KiB de tabelas por aplicativo.

Em colisões entre formas indexadas e malhas, o [filtro de triângulos](../platforms/godot/dynamics/hull_triangle.h) testa separação na direção da normal da face e das normais internas das três arestas. Inclui as margens das duas formas, o limiar de contato do Bullet e uma tolerância numérica. Se não encontra separação, o Bullet trata o par normalmente. Consultas com distância adicional também seguem o caminho convencional.

Use `C3D_HULL_TRIANGLES=0` para desligar apenas o filtro, ou `C3D_HULL_INDEX=0` para desligar as duas etapas. No modo automático, se o módulo exceder 512 KiB, a C3D recompila sem o índice. Definir `C3D_HULL_INDEX=1` impede essa segunda tentativa. A varredura otimizada precisa estar ativa. Os [testes de suporte](../tests/hull_support.cpp) e [de separação](../tests/hull_triangle.cpp) fazem parte de `tests/godot_dynamics.py`.

O [compilador de cenas](../platforms/godot/aot/spatial.py) examina as conexões estáticas de `body_entered` e `body_exited` de cada `Area3D`. Se todos os métodos só agem dentro de um teste de classe do argumento, o compilador conserva a união das classes aceitas e identifica pares com `RigidBody3D` que não podem executar essas ações. Leituras de sobreposição, conexões dinâmicas ou troca de script desativam essa inferência. Para desligá-la manualmente, use `C3D_AREA_GUARDS=0`.

O teste de máscara ocorre depois da alocação do conjunto persistente de contatos, no caminho convexo que possui esse conjunto. A ordem dos pares importa para o resultado do Bullet. No [replay do PinPal](godot-bowling.md#medir-a-física-com-entradas-fixas), remover pares mais cedo mudou a trajetória. A implementação atual mantém a ordem e evita o cálculo detalhado de dez pares entre o sensor e os pinos.

### Transferência de poses e apresentação

Em uma cena única com Bullet, o exportador verifica quem escreve poses, quais sinais estão conectados e se a árvore pode mudar. Quando o solver controla os corpos, as leituras do script usam propriedades sob demanda com cache por passo. Os sinais de contato continuam sendo processados a cada passo. Escritas de propriedades, personagens, animações e alterações da árvore podem exigir a ponte por nó. O caminho anterior também atende firmwares sem as operações de transferência ou sem os 3 KiB adicionais na reserva do rasterizador.

A física monta até 160 registros de 16 bytes no scratch de `world.bin`, após os primeiros 64 bytes reservados à interface. A ponte usa `nativeRead` e `nativeWrite` em blocos opacos de até 256 bytes. O destino em `c3d.bin` começa após o atlas arredondado a KiB. A operação −7 aplica todas as poses no destino. Apenas cenas de física com mais de 24 malhas e sem carregamento por região usam máscaras de 64 bits e reservam mais 64 KiB para o renderizador. Há até 64 slots 3D e até 96 retângulos simples ligados a corpos 2D. Interfaces mais complexas usam a composição normal. As poses 3D idênticas na precisão de exibição são omitidas. Os retângulos 2D são reenviados para ambos os buffers.

Para câmera fixa com fundo em cache, cada núcleo calcula os limites das malhas que projeta. O renderizador guarda a cobertura por buffer e restaura a área antiga e a atual das malhas modificadas. As demais continuam disponíveis no teste de profundidade. O hart 1 usa XespV para restaurar cor e profundidade em blocos alinhados e expandir RGB565. As verificações de alinhamento e região de memória acontecem em cada chamada. O autoteste de instruções é reaproveitado por escala. O outro núcleo segue pelo caminho escalar.

Na imagem de jogos a indicação `CELER_SCREEN_PIPELINE` permite avançar a simulação durante a espera da troca. O driver só libera o buffer anterior após a confirmação da GDMA. O firmware antigo ignora a indicação. A frequência da física e o máximo de passos continuam vindo do projeto.

## Cobertura e lacunas

| Área | Implementação atual | Limites relevantes |
|---|---|---|
| Corpos | Rígidos, estáticos, animáveis, áreas, poses, velocidades, força, impulso, torque, massa, gravidade, repouso, mudança de estado do sono, forças constantes e congelamento | Há integração personalizada, centro de massa e inércia manuais, exceções de colisão e travas de eixo 3D. O instante do callback, CCD, modos de congelamento e materiais têm diferenças entre os solvers. |
| Superfícies | Combinação de atrito e restituição com [rough e absorbent](https://docs.godotengine.org/en/stable/classes/class_physicsmaterial.html), esteiras com velocidade linear e angular em [corpos estáticos](https://docs.godotengine.org/en/stable/classes/class_staticbody2d.html) | O Box2D aplica a velocidade tangencial no primeiro ponto de contato. Ainda falta validar superfícies rotativas com vários pontos. |
| Formas 2D | Retângulo, círculo, cápsula composta, polígonos convexos divididos em peças de até oito vértices, segmentos, CollisionPolygon2D, formas compostas, plataformas de mão única | Segmentos em corpos não rígidos. A cápsula composta e a resposta de mão única são aproximações. O controlador analítico mantém suas próprias restrições. |
| Formas 3D | Caixa, esfera, cápsula, cilindro, convexos, CollisionPolygon3D, malha côncava, HeightMap e plano | Malha côncava, mapa e plano exigem corpo estático. Até 4.096 vértices enviados por forma, 682 células na conversão de altura. |
| Contatos | Máscaras de 32 bits, sinais de entrada e saída por corpo, área e forma. O estado direto oferece índices, pontos, normais, velocidades e impulsos | O estado lê os contatos do último passo concluído, limitado por `max_contacts_reported`. Não há garantia de mesma ordem dos contatos. |
| Consultas | RayCast e ShapeCast 2D e 3D, exceções por nó e RID, ponto, raio, interseção, repouso, movimento e pares de contato. As seis operações de estado direto têm variantes `_into` | Até 64 resultados. Uma ocorrência por forma. As frações segura e insegura de `cast_motion` e `ShapeCast` são estimadas a partir do primeiro impacto. Em 3D a consulta pontual usa uma esfera de raio 0,00001 m. |
| Alterações em jogo | Criação de donos, adição e remoção de várias formas por dono, transformação local, índices compactados, polígonos, grade de altura e casco a partir de irmãos | Atualização no próximo passo para propriedades de nós. Há limitações em recursos compartilhados, mudanças de hierarquia, polígonos degenerados e escala. |
| Servidores | Corpos, áreas, formas, espaços, juntas e malhas deformáveis por RID, estado direto, forças, filtros, exceções, callbacks e contadores | Espaços lógicos compartilham o solver da dimensão. Há diferenças de ordem, recuperação de penetração e identidade global de objetos. |
| Campos de áreas | Gravidade direcional e pontual, amortecimento linear e angular em ordem de prioridade. Combinação e substituição com e sem interrupção | Scripts podem alterar parâmetros em execução. Os testes cobrem três campos direcionais sobrepostos. A equivalência da queda radial continua pendente. |
| Personagens | Controlador 2D existente e varredura convexa 3D com deslizamento, chão, teto, parede, encaixe no piso e transporte por plataforma | Falta validar rampas e plataformas rotativas em todos os eixos. A composição de rotações da plataforma é aproximada. Cenas apenas de personagem 3D podem seguir pelo perfil anterior. |
| Juntas | Pin, Groove e DampedSpring em 2D. Hinge, Pin, Slider, ConeTwist e Generic6DOF em 3D. Nós, RIDs, âncoras, motores, limites e mudanças durante o jogo | O desvio angular máximo nas seis amostras da dobradiça de DualLab foi de 0,377 rad em relação ao Godot 4.8. |
| Cena e scripts | Uma árvore ES5 compartilhada, sinais e parte de GDScript | Uma cena com Bullet, uma câmera, luzes fixas e até 64 slots de modelos. Faltam múltiplos mundos explícitos e criação dinâmica geral. |

### Inventário do Godot 4.8

A [matriz por classe](godot-physics-coverage.csv) inclui as propriedades, métodos e sinais declarados em cada classe, com herança indicada na coluna `base`. A versão 4.8 estável expôs 94 classes no recorte, com 574 propriedades, 1.575 métodos e 36 sinais. A avaliação manual identificou **91 classes com cobertura parcial e 3 de infraestrutura**. Todas as dez classes antes pendentes têm implementação inicial. A contagem por classe não mede a fração de métodos funcionais. Uma classe parcial pode ter poucos membros implementados. As listas nas três últimas colunas descrevem a API de referência inteira, inclusive os membros ausentes no C3D.

A coluna `metodos_fora_do_vocabulario` conta por classe os métodos públicos que o compilador não reconhece. Exclui callbacks virtuais iniciados por sublinhado, classes de infraestrutura e o construtor especial das consultas por raio. O levantamento passou de **295 entradas em 38 classes para zero**. A contagem inclui o mesmo nome em classes diferentes. O compilador usa um vocabulário compartilhado. A presença de um nome não garante a implementação em cada tipo, sobrecarga ou perfil de exportação.

Os testes também consultam os métodos disponíveis nos próprios objetos exportados. [JointLab](../tests/joint_physics.js) verifica os dois servidores e as classes de juntas. [AdvancedLab](../tests/advanced_physics.js) verifica as operações opcionais de corpos deformáveis. A existência de uma função no receptor e o comportamento medido são verificações distintas.

O recorte parte das famílias em [godot_physics_api.gd](../tests/godot_physics_api.gd) e exclui gerenciadores e interfaces de extensão. A análise de integração com mapas, animações, renderização, áudio e GDScript requer testes adicionais. Para atualizar a matriz, execute os comandos abaixo. A geração aponta divergências no conjunto de classes para revisão manual.

```bash
mkdir -p build/dynamics
godot --headless --path tests/fixtures/mixed_physics -s "$PWD/tests/godot_physics_api.gd" -- "$PWD/build/dynamics/api.json"
.venv/bin/python tests/physics_coverage.py build/dynamics/api.json docs/godot-physics-coverage.csv
```

### Dez classes na cena mista

A cena [AdvancedLab](../tests/fixtures/advanced_physics/world.tscn) usa nós do editor e [GDScript](../tests/fixtures/advanced_physics/world.gd). O exportador seleciona os módulos de veículo e deformação ao detectar os respectivos nós. O exportador também ativa a escrita de vértices no rasterizador somente para jogos com malhas deformáveis. Esses módulos são empacotados no jogo. O teste usa a exportação padrão para CelerOS com scripts ES5 e motores nativos. O [perfil experimental APP1](godot-native-app.md) tem suporte próprio e não executa essa cena mista.

| Classes | Comportamento implementado | Limites |
|---|---|---|
| [WorldBoundaryShape2D](https://docs.godotengine.org/en/stable/classes/class_worldboundaryshape2d.html) | Normal, distância e transformação local em corpo estático | O Box2D recebe uma faixa finita. Objetos muito distantes ou muito profundos podem escapar. |
| SeparationRayShape2D e SeparationRayShape3D | Sondas em `move_and_slide`, com comprimento e opção de deslizar em rampas | Ainda falta resolver todos os casos de recuperação, movimento de teste e consultas independentes. |
| [SpringArm3D](https://docs.godotengine.org/en/stable/classes/class_springarm3d.html) | Raio ou primitiva, margem, máscara, exceções e posicionamento dos filhos | O teste mede um filho Node3D. Falta a pirâmide automática da câmera e validação de hierarquias em rotação. |
| [VehicleBody3D](https://docs.godotengine.org/en/stable/classes/class_vehiclebody3d.html) e VehicleWheel3D | [Veículo do Bullet](../platforms/godot/dynamics/vehicle.h), suspensão, motor, freio, direção, tração, contato, derrapagem e RPM | Faltam rodas criadas em execução e equivalência sobre plataformas e terreno irregular. |
| [PhysicalBone2D](https://github.com/godotengine/godot/blob/master/scene/2d/physics/physical_bone_2d.cpp) | Ativação, seleção do osso por caminho ou índice e configuração automática da junta na exportação | Reconexão de juntas e pilha de modificadores 2D incompletas. |
| PhysicalBone3D e PhysicalBoneSimulator3D | Seleção por hierarquia, início e fim, exceções, poses e ligação por juntas | A cena mede a queda de um osso. Faltam deformação por pesos, mistura com animações e validação de cadeias articuladas. |
| [SoftBody3D](https://docs.godotengine.org/en/stable/classes/class_softbody3d.html) | [Solver de partículas e restrições de distância](../platforms/godot/dynamics/deform.h), pinos, forças, pressão, arrasto, colisão dos vértices e envio da malha ao renderizador | Uma superfície triangular com 3 a 2.048 pontos, sujeita à memória disponível. A colisão atua apenas sobre o tecido. Faltam autocolisão, equivalência do vento por face, recálculo das normais e resposta do corpo rígido. |

O [teste de referência](../tests/advanced_physics.py) executa o Godot 4.8 e a exportação no computador. O [comparador](../tests/advanced_physics.js) verifica 15 campos nos 106 passos de 75 a 180, inclusive na frenagem e na exclusão da parede pelo braço no passo 150. Na pista plana, o desvio máximo foi inferior a 0,009 RPM e 0,0001 m/s. No passo 180, a roda marcou −7,069 RPM no Godot e −7,064 RPM no C3D. O ponto livre do tecido estava em 1,087 e 1,079 m, respectivamente.

A adaptação segue o [VehicleBody3D da versão testada](https://github.com/godotengine/godot/blob/6b1d9928d/scene/3d/physics/vehicle_body_3d.cpp) para a origem do raio da suspensão, o impulso de freio por roda, a ordem da leitura de velocidade do chassi e o cálculo de RPM. Em pisos de uma caixa, a ponte refina o ponto e a normal na caixa orientada para evitar derrapagem provocada por erro numérico. Ainda faltam ensaios com curvas, rampas e plataformas móveis.

O teste de malha altera a massa e a posição de um pino pelo servidor. Também cria outro corpo pelo RID de uma malha exportada de SoftBody3D, altera transformação e velocidade, remove o corpo do espaço, lê os vértices pelo adaptador de renderização e libera o RID. A troca de malha está limitada aos corpos criados pelo servidor. O adaptador fornece vértices e limites e ainda depende da integração com o consumidor de renderização.

### Servidores e juntas em execução

A [cena JointLab](../tests/fixtures/joint_physics/world.gd) configura os motores de um pino 2D e de uma dobradiça 3D, inverte os dois, converte uma segunda junta 2D de pino em trilho sem trocar o RID e libera a carga em ambas as dimensões. As juntas da cena e as chamadas de [PhysicsServer2D](https://docs.godotengine.org/en/stable/classes/class_physicsserver2d.html) e [PhysicsServer3D](https://docs.godotengine.org/en/stable/classes/class_physicsserver3d.html) compartilham o registro de parâmetros. A ponte reconstrói apenas as restrições alteradas antes do passo seguinte.

```bash
.venv/bin/python tests/advanced_physics.py --joints --s31 build/joints
```

O [comparador](../tests/joint_physics.js) verifica 20 passos entre 1 e 105, incluindo a partida, a inversão dos motores, a mudança para trilho e a liberação das cargas. No host, o desvio máximo de posição ficou abaixo de 0,0015 px em 2D e 0,000011 m em 3D. O [mesmo comparador de movimento](../tests/joint_check.js) roda no diagnóstico da S31 a cada callback de física. Aceita até 0,01 px e 0,0001 m de erro de posição, 0,05 px/s e 0,001 m/s de velocidade e 0,001 e 0,02 rad/s nos motores 2D e 3D.

O teste no host também exercita os oito tipos de juntas, descarte de RIDs, pausa, consultas a espaços distintos, formas, donos com várias formas e movimento sincronizado. Compara com o Godot o modo inicial de corpos criados por RID, parâmetros e estados iniciais, máscaras, mudanças de modo, gravidade pontual e os quatro parâmetros de vento 3D. O descarte exige que o C3D rejeite um RID liberado.

A [captura do JointLab na Guition S31](images/physics-s31-joints.png) confirma **20 de 20 passos dentro das tolerâncias** com CelerOS 1.22.0. O motor 2D chegou a 0,797 rad/s no primeiro passo. No passo 74, a posição no trilho era 120,053 px. No passo 105, após soltar as cargas, a placa mostrou 207,234 px e 1,127 m. A referência do Godot foi 207,235 px e 1,127 m. O teste compara cada passo selecionado mesmo quando há vários passos por quadro. A última linha confirma as consultas de mundo e de colisão entre formas. O ensaio mede comportamento funcional. A vazão e os FPS são medidos separadamente.

Ainda há diferenças que exigem testes específicos.

- Os espaços filtram pares e consultas e permitem suspender corpos. Há um relógio e um solver por dimensão. A contagem de iterações afeta a dimensão inteira. Outros parâmetros ficam registrados e alguns dependem de constantes internas dos motores. Os contadores usam corpos ativos, contatos e componentes conectados do solver local.
- A prioridade de junta 3D ajusta as iterações da restrição. A [rotação alvo de Generic6DOFJoint3D](https://docs.godotengine.org/en/stable/classes/class_generic6dofjoint3d.html) é convertida em equilíbrios angulares nas molas. Viés, suavidade, forças máximas e amortecimento ainda não têm equivalência para todas as juntas. O trilho 2D usa uma junta de roda com limites de translação para preservar a rotação livre.
- A criação de forma personalizada retorna RID vazio e diagnóstico, como no GodotPhysics3D 4.8 consultado. A colisão direta 2D usa os pares convexos do Box2D. Raios de separação trabalham no controlador. O desenho de formas e a malha de depuração cobrem um subconjunto da representação visual.
- Canvas, cenário e mapas de navegação têm identificadores locais. As referências de ambiente e câmera e os parâmetros de áudio são acessíveis por script. Ainda faltam integração com os servidores de navegação, aplicação dinâmica do ambiente no rasterizador, mixagem de barramentos e reverberação. O vento usa forças por ponto da malha.
- Estas funções foram exercitadas na exportação ES5 com módulos nativos. O perfil experimental APP1 tem outra implementação.

### Testes funcionais na S31

```bash
.venv/bin/python tests/advanced_physics.py --s31 build/parity
python3 ../CelerOS/tools/celerctl.py -p "$PORT" apps install --sd --run build/parity/GAdvancedLab
```

A [captura da cena mista](images/physics-s31-advanced.png) registra dois quadros apresentados na placa. No passo 130, a roda girava a 90,565 RPM e a distância do braço era 1,85 m. No passo 186, após a frenagem e a exclusão da parede, a distância passou a 4 m. O ponto preso do tecido permaneceu em Y = 2 m e o livre chegou a 1,064 m. A indicação `server true` confirma a leitura dos limites, da massa e do pino pelo servidor. A cena continuou usando os 60 Hz configurados. O teste registra estados após a apresentação e não mede a frequência sustentada.

O [teste de consultas](../tests/godot_queries.py) cobre callbacks de integração de forças e monitoramento no [PhysicsServer2D](https://docs.godotengine.org/en/stable/classes/class_physicsserver2d.html), sincronização e escrita de velocidade no estado direto do [PhysicsServer3D](https://docs.godotengine.org/en/stable/classes/class_physicsserver3d.html). O tensor inverso parte da inércia diagonal no referencial do corpo. O teste usa um corpo alinhado com inércia explícita. O campo `Lifetime` da captura reúne esses testes com a criação e a liberação dos corpos.

O teste cria uma cópia da cena mista, executa o Godot, exporta a cena e compara o resultado com o módulo C++ no host. Após 90 chamadas do integrador personalizado, o corpo chegou a 388,998 px no C3D e 389 px no Godot. A tolerância em X é de 0,003 px. O teste de `get_rest_info()` mede a velocidade no ponto de contato de superfícies em rotação nas duas dimensões. A opção abaixo também gera a aplicação isolada `GDualMeter` para o cartão. Ela ocupa a mesma pasta dos testes de carga. Instale apenas quando essa pasta puder ser substituída.

```bash
.venv/bin/python tests/godot_queries.py --s31 build/queries
python3 ../CelerOS/tools/celerctl.py -p "$PORT" apps install --sd --run build/queries/GDualMeter
```

Na [captura da Guition S31](images/physics-s31-resources.png), a apresentação ocorreu após 96 passos. O corpo 2D chegou a 395,947 px e manteve Y em 100 px. A origem do corpo com eixo travado permaneceu em (2, 2, 2). A consulta detectou o piso e o poste, os sinais por forma registraram uma entrada e uma saída, e as alterações de colisores passaram. O teste também criou dois corpos por RID, acompanhou a queda, consultou ambos por raios e liberou as formas antes dos corpos. As consultas por objeto e por RID de forma passaram. Esse ensaio verifica funcionalidade. As medições de capacidade abaixo são da revisão anterior às novas consultas e aos callbacks.

### Integração por passo

O [teste diferencial de integração](../tests/godot_integration.py) gera três projetos mistos com 26 corpos cada. Compara um segundo de simulação a 30, 60 e 90 Hz com 8, 16 e 24 iterações, respectivamente. O Godot é executado na frequência da física para que o primeiro passo observado já tenha avançado o mundo. A exportação roda nessa mesma frequência e também a 30 quadros/s. O teste confere a quantidade de callbacks e os estados físicos ao fim de cada quadro. As cinco execuções produzem 6.240 comparações de estados de corpos no host. Essas frequências controlam o relógio do teste e não medem a vazão do hardware.

A ponte envia o número de iterações ao criar o mundo, inclusive nas cenas sem juntas. O teste confere a configuração que chega aos dois motores. Uma chamada posterior a `space_set_param` continua podendo alterá-la.

A cena inclui queda e rotação com quatro valores de amortecimento, integração manual com `integrate_forces()`, motores 2D com seis raios e duas massas e pinos 3D com quatro valores de amortecimento. As adaptações de Box2D e Bullet são geradas no cache de compilação a partir das versões fixadas. Projetos com juntas usam a contagem de iterações exportada pelo Godot em cada dimensão. Um valor explícito definido pelo servidor tem precedência.

### Colisões complexas e juntas avançadas

O [teste ComplexLab](../tests/complex_physics.py) executa a [mesma cena](../tests/fixtures/complex_physics/world.tscn) com GodotPhysics3D e Jolt Physics no Godot 4.8. Cada execução gera sua própria referência e exporta o ZIP do projeto. O C3D usa Box2D e Bullet nos dois casos. A configuração original de física 3D seleciona o tratamento das juntas, da estabilização e das consultas. A frequência do projeto é preservada.

Por configuração, o [comparador](../tests/complex_check.js) verifica os componentes de posição, velocidade e rotação exercitados por oito corpos em 60 passos e o retorno de 81 consultas. O cenário inclui os seguintes casos.

- A mola 2D muda o comprimento de repouso no passo 30. No mesmo passo, os motores linear e angular de seis graus de liberdade invertem o sentido.
- O trilho e a junta de seis graus de liberdade recebem velocidades lineares e angulares simultâneas. Dois corpos separados exercitam os limites de balanço e torção de ConeTwist.
- As consultas 2D usam polígono convexo, segmento e pares de segmentos côncavos. Em 3D há casco convexo, corpo composto, malhas com uma ou duas faces de colisão e mapa de altura irregular. Os raios verificam índice da forma, face, altura e normal. Os nós ShapeCast nas duas dimensões exercitam acerto, ausência de contato e sobreposição inicial.
- A varredura 3D cobre movimentos de 0,4 a 28 m. Quando a forma já começa dentro de um dos filhos de um corpo composto, a referência GodotPhysics3D permite encontrar outro filho. A referência Jolt exclui esse corpo da varredura.

A [implementação de referência do GodotPhysics3D](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_3d/joints/godot_generic_6dof_joint_3d.cpp#L503-L530) não aplica todos os parâmetros de motor e mola. Os dois perfis respeitam as diferenças medidas. No Jolt, o trilho bloqueia rotação e a correção de posição ocorre após a integração. As [restrições nativas](../platforms/godot/dynamics/joint_rows.h) participam do solver do Bullet.

Limites atuais incluem 255 pontos por consulta convexa 2D e 4.096 vértices para pares de segmentos 2D ou casco 3D. O teste aceita erro absoluto de 0,004 para a mola 2D, 0,00025 para os componentes dos corpos 3D e 0,0001 para altura e normal dos raios. Para as frações, o limite é 0,0003 ou 0,001 nas varreduras verticais do Jolt com arestas arredondadas. Identificadores de forma e face e contagens devem coincidir. Ainda falta cobrir cadeias com vários corpos dinâmicos, contatos simultâneos com atrito, limites angulares combinados, forças saturadas e consultas com escala não uniforme.

Na Guition S31 com CelerOS 1.22.0, os dois pacotes passaram nos 60 passos e nas 81 consultas cada. A tabela mostra o maior valor absoluto das diferenças em cada grupo de componentes. As colunas reúnem grandezas com unidades diferentes e servem para verificar as tolerâncias, sem representar uma distância física única.

| Referência e captura na S31 | Mola 2D | Corpos 3D | Consultas aprovadas |
|---|---:|---:|---:|
| [GodotPhysics3D](images/physics-s31-complex-godot.png) | 0,002039 | 0,000205 | 81/81 |
| [Jolt Physics](images/physics-s31-complex-jolt.png) | 0,002039 | 0,000109 | 81/81 |

No computador há uma terceira execução com Jolt, índices de face ativados, três iterações de posição e fator de estabilização 0,1. A comparação é funcional. Ela não mede a capacidade de manter 60 Hz de física e 30 FPS.

Para gerar os dois diagnósticos com os mesmos dados e tolerâncias do computador, use `.venv/bin/python tests/complex_physics.py --s31 build/complex-lab`. Os pacotes ficam em `GodotPhysics3D/GComplexLab` e `JoltPhysics/GComplexLab` sob o diretório escolhido. Instale um de cada vez no cartão SD. A tela apresenta os desvios máximos ou o primeiro erro. O diagnóstico encerra sozinho.

### Correntes, atrito e limites angulares combinados

O [CoupledLab](../tests/fixtures/coupled_physics/world.tscn) combina oito corpos móveis em 2D e 17 em 3D na mesma cena. O [script de referência](../tests/coupled_reference.gd) registra posição, orientação e velocidades linear e angular em todos os 60 passos. São 15.120 componentes por execução. No computador, o [teste](../tests/complex_physics.js) recria o mundo no mesmo módulo nativo e repete a comparação com um e dois passos por quadro. O relógio de física continua a 60 Hz. São três configurações de referência, as mesmas do ComplexLab.

- Cada corrente tem três elos, com mais massa no centro. No passo 21, o último elo recebe um impulso, fora do plano em 3D. Em 2D, o pino central tem viés e suavidade próprios. O último tem motor e alcança os dois limites angulares medidos pela direção entre os centros dos corpos.
- Em 2D, uma caixa inverte o movimento e outra para sobre a emenda de dois pisos de materiais diferentes. Um segundo impulso desloca esta caixa totalmente para o piso de menor atrito.
- Em 3D, uma caixa com rotação travada recebe uma força de 4,5 N paralela à interseção do chão e da parede. O atrito do chão sozinho não basta para mantê-la em repouso. Os dois apoios juntos seguram a caixa até o impulso do passo 10. Outro impulso inverte o movimento no passo 31.
- ConeTwist e Generic6DOF recebem rotação simultânea nos três eixos. A cena inclui limites assimétricos, torção travada e um eixo de balanço travado.

Os máximos abaixo são erros absolutos por componente no computador com as configurações padrão do Godot 4.8. A comparação usa o ZIP exportado e o módulo nativo compilado para o computador.

| Grandeza | GodotPhysics3D | Jolt Physics |
|---|---:|---:|
| Posição dos elos 2D | 0,00162 px | 0,00162 px |
| Posição dos elos 3D | 0,016 mm | 0,016 mm |
| Velocidade da caixa contra chão e parede | 0,00030 m/s | 0,000027 m/s |
| Velocidade angular de Generic6DOF com três limites | 0,00024 rad/s | 0,00156 rad/s |
| Posição da caixa livre `Drift` | 0,176 mm | 0,015 mm |
| Velocidade angular de `Drift` | 0,00669 rad/s | 0,000074 rad/s |
| Velocidade vertical da caixa 2D inclinada `Spin2` | 0,00780 px/s | 0,00780 px/s |

#### Deslizamento com rotação livre

Na cena, `Drift` parte a 3 m/s em X e 2 m/s em Z. Com GodotPhysics3D, no passo 9 os pontos de apoio percorreram 49,5 mm. A distância está abaixo dos 50 mm de separação máxima e acima dos 10 mm de reciclagem da referência. Dois pontos antigos e dois novos ficam na mesma borda. A caixa inclina no passo 10. O [tratamento de faces no C3D](../platforms/godot/dynamics/sliding_face.h) preserva os contatos por um passo, seleciona os mais profundos e recalcula o impulso tangencial depois de cada impulso normal. O desvio de posição caiu de 10,31 mm para menos de 0,18 mm. O erro de velocidade angular caiu de 0,322 para menos de 0,0067 rad/s. Os dois param no passo 53.

O perfil Jolt aplica o atrito no centro da face plana, com massa efetiva por direção e limite de torque em função da distância dos apoios ao centro. O caso `Crate` usa uma caixa retangular de 2 kg. Ela para no passo 54 com Jolt e no 53 com GodotPhysics3D. O [comparador](../tests/complex_check.js) verifica o estado de repouso em cada passo contra a respectiva referência. Também há deslizamentos lentos, laterais, em sentido inverso, com atrito menor, rotação inicial e uma caixa larga girada sobre o piso.

Em 2D, `Spin2` começa com velocidade angular de 0,1 rad/s. O teste verifica a alternância de apoio entre as extremidades e a inversão de rotação. O adaptador do Box2D concentra a reação no canto mais profundo quando os dois apoios coincidem e separa a correção de penetração da velocidade física.

Para uma caixa livre sem restituição sobre uma única face estática, o perfil GodotPhysics3D recorta os apoios no referencial da superfície, inclusive em rampas e bordas. O caminho especializado do perfil Jolt para deslizamento com torção exige apoio horizontal completo. O BranchLab cobre apoios horizontais simultâneos. Corpos com juntas continuam no solver geral. A comparação mais sensível é `Spin`, com rotação no eixo vertical. O erro máximo chega a 0,0212 rad/s no perfil GodotPhysics3D.

Na Guition S31 com CelerOS 1.22.0, as capturas de [GodotPhysics3D](images/physics-s31-coupled-godot.png) e [Jolt Physics](images/physics-s31-coupled-jolt.png) registram 60 passos aprovados por perfil, com os 25 corpos simultâneos. O diagnóstico usa o mesmo comparador do computador. A tela mostra o maior desvio por corpo, misturando unidades, ou o primeiro erro. Use os testes de carga para medir a vazão.

Para gerar os diagnósticos da S31, execute `.venv/bin/python tests/complex_physics.py --coupled --s31 build/coupled-lab`. As pastas `GodotPhysics3D/GCoupledLab` e `JoltPhysics/GCoupledLab` contêm aplicativos independentes para o cartão SD.

## Rampas, bordas, pilhas e colisões entre caixas móveis

O [SupportLab](../tests/fixtures/support_physics/world.tscn) executa 24 corpos móveis em 2D e 24 em 3D. Cada caixa mede 100 px de lado em 2D e 1 m em 3D. O [teste](../tests/complex_physics.py) coleta a referência no Godot 4.8, exporta a mesma cena e compara 25.920 componentes de posição, velocidade, rotação e velocidade angular por execução. O computador simula quadros de 1/60 s, de 1/30 s e uma sequência variável de 1/120 s, 1/30 s e 1/120 s. A sequência deve avançar zero, dois e um passo de física, respectivamente. O teste verifica os 60 passos em todos os casos, incluindo os intermediários. Os três perfis são GodotPhysics3D, Jolt Physics e Jolt com parâmetros de projeção personalizados. A referência 2D usa GodotPhysics2D nos três casos.

- `Ramp` desliza a 0,37 rad com atrito 0,2. `Tilt` começa a 0,78 m/s em uma rampa de 0,265 rad com uma inclinação adicional de 0,006 rad em relação à superfície. `Hold` permanece em repouso na inclinação oposta de 0,30 rad com atrito 0,7. O [comparador](../tests/complex_check.js) confere a velocidade ao longo da rampa separadamente da oscilação normal.
- `Edge` e `Lip` deixam plataformas em sentidos opostos, com velocidades iniciais de 3,6 e 3,2 m/s. Em Jolt, a normal entre as quinas arredondadas permite detectar quando a caixa já se afasta da borda. O Box2D recorta o apoio na borda real. O Bullet testa a separação pelo plano inferior da caixa para descartar contatos antigos.
- `Base`, `Middle` e `Top` formam uma pilha de três caixas. `Lower` sustenta `Cap` com deslocamento lateral de 8% da largura. A correção de penetração considera os corpos vizinhos e fica separada da velocidade física. O teste verifica a ordem das alturas e o repouso final.
- `Foot`, `Core`, `Neck` e `Crown` formam uma pilha com deslocamentos laterais alternados. O topo começa a −25 px/s em 2D e −0,25 m/s em 3D. A referência verifica a inversão do movimento e o teste compara cada camada a cada passo.
- `Plinth`, `Block`, `Tier` e `Peak` formam uma segunda pilha de quatro caixas, com massas de 2, 1, 1 e 0,5 kg. O topo começa com velocidade positiva de 25 px/s em X no 2D e 0,25 m/s em Z no 3D.
- `Left` e `Right` têm massas na proporção 1 para 2 e colidem de frente no passo 32. `Push` e `Load` colidem fora do centro e giram. A resposta começa no passo 22 em GodotPhysics e no 21 em Jolt 3D, que antecipa contatos a até 2 cm. A comparação inclui o passo de impacto e o momento linear do par em cada eixo.
- `Near` e `Far` passam em sentidos opostos com uma folga de 1 px em 2D e 1 cm em 3D. Em GodotPhysics as velocidades só mudam pelo amortecimento. Em Jolt as bordas arredondadas produzem um impulso lateral no passo 22, ainda sem sobreposição. Para faces paralelas com quatro pontos de apoio, o adaptador calcula a normal entre os núcleos das caixas, projeta as extremidades e aplica o atrito no centro da região de contato.

Maiores erros absolutos de posição por componente medidos no computador, arredondados para cima, com os perfis padrão

| Cenário | 2D (px) | GodotPhysics3D (mm) | Jolt Physics (mm) |
|---|---:|---:|---:|
| Rampas e repouso | 0,007 | 0,636 | 0,10 |
| Queda da borda direita | 0,005 | 0,048 | 1,81 |
| Queda da borda esquerda | 0,005 | 0,215 | 1,61 |
| Pilha de três caixas | 0,009 | 0,016 | 0,016 |
| Pilha deslocada | 0,002 | 0,016 | 0,015 |
| Pilha de quatro com velocidade lateral | 0,004 | 0,016 | 0,016 |
| Pilha de quatro com massas diferentes | 0,004 | 0,016 | 0,016 |
| Impactos móveis | 0,003 | 0,035 | 0,15 |
| Passagem com folga | 0,003 | 0,03 | 0,27 |

No perfil GodotPhysics, os maiores desvios de velocidade angular nas duas rampas ficaram abaixo de 0,00004 rad/s em 2D e de 0,0075 rad/s em 3D. A comparação verifica o sentido das oscilações a cada passo. A rampa 2D que começa com a caixa paralela à superfície é sensível ao arredondamento na troca de canto. Na S31, o [cosseno](../platforms/godot/dynamics/port.cpp) usa um polinômio par para ângulos de até π/4 em módulo. As rotinas de contato do Box2D, incluindo a colisão de polígonos, usam multiplicação e soma separadas. Com a operação fundida na colisão de polígonos, o erro de posição de `Ramp2` chegou a 0,217 px e a velocidade ao longo da rampa divergiu no passo 25.

### Oscilação transitória das pilhas

No perfil GodotPhysics3D, o [adaptador](../platforms/godot/dynamics/contacts.h) resolve a coluna inteira de cima para baixo em cada iteração. O [recorte das faces](../platforms/godot/dynamics/sliding_face.h) preserva até quatro contatos por par, com os pontos locais, a carga normal e o vetor de atrito do passo anterior. Quando novos pontos mais profundos substituem os de uma borda, a carga se desloca e a pilha oscila. O cálculo combina as velocidades de correção e de movimento antes de atualizar a posição e ortonormaliza a base após a rotação. A especialização exige caixas livres, quase verticais, com apoio direto ou indireto sobre bases estáticas. Juntas, contatos laterais, CCD ou restituição mantêm a ilha no solver geral.

Em `Top3`, a velocidade lateral da referência passa de −0,04385 m/s no passo 11 para +0,14006 m/s no 18. O maior erro de velocidade por componente caiu de 0,142 para menos de 0,000016 m/s nos 60 passos. Em `Cap3`, o maior erro angular caiu de 0,115 para menos de 0,000046 rad/s. As quatro pilhas nesse perfil têm limites de 0,00005 m para posição, 0,00005 m/s para velocidade, 0,00005 rad para orientação e 0,0001 rad/s para velocidade angular. As pilhas de duas e três caixas ainda têm verificações independentes de repouso. O [compilador](../platforms/godot/dynamics/build_native.py) separa `btRigidBody.cpp` das demais rotinas de dinâmica. Isso mantém o arredondamento do tensor de inércia consistente com a referência e permite que o solver sequencial do Bullet continue usando operações fundidas na S31.

No perfil Jolt, o [adaptador de contatos](../platforms/godot/dynamics/jolt_face.h) ordena os pares de uma coluna pela chave das formas, recorta as faces e reaproveita os impulsos anteriores. Cada iteração aplica atrito no centro da região de contato, limita a torção pela carga e distância de cada ponto ao centro e resolve as quatro forças normais. A ordem dos vértices afeta a propagação do movimento. No primeiro passo de cada contato, o solver usa os pontos no espaço global diretamente. Ele grava as coordenadas locais para reutilização nos passos seguintes. O caminho especializado usa quatro pontos por par. Contatos incompletos seguem no solver geral do Bullet. O BranchLab verifica a ordem dos pares após remoções e a correção de impactos profundos.

Na primeira pilha de quatro caixas, o topo inverte o movimento no passo 6 com Jolt. O erro máximo de posição de `Crown3` caiu de 31,18 para menos de 0,016 mm e o de velocidade caiu de 0,177 para menos de 0,000027 m/s. Na segunda pilha, `Peak3` inverte o movimento em Z no passo 4. O erro de posição ficou abaixo de 0,016 mm nas quatro camadas. Em 2D, o maior desvio de velocidade da segunda pilha caiu de 0,741 para menos de 0,00154 px/s. Nas quatro pilhas do SupportLab, o maior desvio foi de 0,00158 px/s em `Top2`. O limite por componente passou a 0,003 px/s e 0,00004 rad/s. O teste também verifica o sentido da velocidade e da rotação dos quatro topos sempre que a leitura supera a resolução de Q16.16. Em 60 passos, a referência muda o sentido lateral seis vezes em `Crown2` e oito em `Peak2`. As quatro pilhas 3D usam os mesmos limites nos dois perfis.

O teste adicional no computador repete a primeira pilha oito vezes na mesma cena com Jolt. As bases ficam entre 0 e −70 m de altura e os pares de contato recebem IDs diferentes. Há cinco inversões de movimento por topo em 60 passos. A segunda inversão ocorre no passo 17, 18 ou 19, conforme a pilha. O comparador verifica o sentido em cada passo e admite velocidade zero quando a magnitude da referência está abaixo da resolução de 1/65.536 m/s. Os maiores desvios nos 32 corpos ficaram abaixo de 0,056 mm, 0,00035 m/s, 0,000038 rad e 0,00019 rad/s.

Na Guition S31, as capturas de [Jolt Physics](images/physics-s31-support-jolt.png) e [GodotPhysics3D](images/physics-s31-support-godot.png) registram os 60 passos aprovados com 48 corpos em cada execução. Em Jolt, os erros máximos de posição indicados para `Crown3` e `Peak3` foram 0,016 e 0,015 mm. Em GodotPhysics3D, ambos indicaram 0,015 mm. Os dois pacotes usam o mesmo `world.bin` de 473.216 bytes. Com o renderizador de 45.120 bytes, sobraram 5.952 bytes no limite de código nativo. O diagnóstico verifica compatibilidade e não mede a taxa de quadros na placa.

Execute `.venv/bin/python tests/complex_physics.py --support` ou use o teste CTest `support_physics`. Com `--s31 build/support-lab`, o comando também gera `GodotPhysics3D/GSupportLab` e `JoltPhysics/GSupportLab` para o SD. Cada aplicativo executa o mesmo comparador e mostra o maior erro de posição por corpo ou a primeira divergência.

## Pilhas com múltiplos apoios, recriação e impactos profundos

O [BranchLab](../tests/fixtures/branch_physics/world.tscn) acompanha 13 corpos móveis em cada dimensão por 60 passos a 60 Hz. O [comparador](../tests/complex_check.js) verifica posição, velocidade, rotação e velocidade angular a cada passo. No computador, cada configuração roda a 60 FPS, a 30 FPS e com quadros alternando entre zero, dois e um passo de física. Cada execução compara 13.968 componentes ao substituir o topo ou 14.004 ao substituir a caixa do meio. A referência vem do Godot 4.8 com GodotPhysics2D e com GodotPhysics3D ou Jolt no espaço 3D.

- A viga de `High` se apoia em duas bases estáticas e sustenta mais duas caixas. A viga de `Cargo` repousa sobre dois pilares móveis. O solver 3D guarda os contatos separadamente por apoio, agrupa os pares pela ilha de simulação e aplica a gravidade e a integração uma vez por corpo.
- O [script](../tests/fixtures/branch_physics/world.gd) chama `queue_free()` nos topos `Fresh2` e `Fresh3` nos passos 12 e 32. Nos passos 14 e 34, instancia novas cenas com os mesmos nomes. O teste verifica a marca de remoção, a ausência dos nós no passo seguinte e a identidade das novas instâncias. O perfil Jolt reutiliza primeiro o último identificador liberado e incrementa sua geração. Isso muda a ordem de resolução dos contatos e o instante em que o topo inverte o movimento. O exportador JS aceita o corpo 3D pré-carregado com filhos de colisão simples, sem outra cena renderizada.
- `Hit` e `Drop` chegam à base com velocidades iniciais de 30 e 10 m/s. `Overlap` começa com 15 cm de interpenetração. O Box2D aplica o viés sobre a separação dos polígonos sem o corte anterior em 20 cm. O perfil Jolt corrige a posição e a orientação por ponto após integrar as velocidades. A projeção preserva a folga de 2 cm, limita a profundidade corrigida por iteração e respeita `position_steps` e `baumgarte_stabilization_factor`. A execução extra no computador usa três iterações e fator 0,1.

Uma [segunda variante](../tests/fixtures/branch_physics/middle/world.gd) remove as caixas do meio, `Layer2` e `Layer3`, nos passos 12 e 32 e as repõe nos passos 13 e 33. O topo cai por um passo, enquanto a base continua no chão. O perfil Jolt conserva a carga do contato que permaneceu ativo e usa a ordem dos identificadores para escolher qual face recortar ao restabelecer o apoio. Na caixa superior, isso reduziu o erro máximo de posição de 0,388 para 0,020 mm e o de velocidade de 0,00616 para 0,000086 m/s. Com GodotPhysics3D, o topo e a caixa recém-criada podem se tocar antes que ela alcance a base. O [solver](../platforms/godot/dynamics/contacts.h) integra os dois corpos livres uma vez por passo e preserva o contato da base com o piso. Ao remover um apoio, mantém a integração em eixo e ângulo durante toda a queda livre e invalida os impulsos do apoio removido. Isso evita que uma conversão intermediária para quaternion mude o canto que recebe o primeiro impulso.

O Godot usa a [ordem de visita da árvore de colisões](https://github.com/godotengine/godot/blob/6b1d9928d/core/math/bvh_public.inc) e [percorre as restrições da ilha](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_3d/godot_step_3d.cpp). Em uma coluna linear com um corpo acima do elo recriado, o C3D pode percorrer primeiro o ramo inferior. Para isso mantém a ordem de uma folha móvel, com seis bytes por entrada e uma troca por passo. Para decidir se visita antes a caixa que cai ou o apoio novo, o adaptador acompanha a [caixa envolvente da forma](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_3d/godot_collision_object_3d.cpp#L143-L168) e a [margem da árvore de colisões](https://github.com/godotengine/godot/blob/6b1d9928d/core/math/bvh_pair.inc#L59-L67). Quando a caixa sai dos limites da folha, o ramo superior ganha prioridade. A posição da folha sobrevive à remoção do apoio, mas a carga antiga é descartada. Essa aproximação não reproduz uma árvore com várias folhas. Acima de 128 corpos móveis permanece a ordem por altura.

No [Box2D adaptado](../platforms/godot/dynamics/build_native.py), os retângulos quase horizontais usam o eixo de menor penetração. O recorte segue o [plano do canto incidente do GodotPhysics2D](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_2d/godot_collision_solver_2d_sat.cpp). Em uma pilha, os pontos seguem a ordem tangencial. Quando muda o identificador da aresta, o solver ainda pode reaproveitar o impulso se os pontos correspondentes estiverem a até 1 cm. Quando a inclinação relativa ultrapassa o [limiar de apoio por segmento do Godot](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_2d/godot_shape_2d.h#L54), a nova carga atua em um vértice. O [histórico do par](../platforms/godot/dynamics/stack_contact.h) guarda até duas normais independentes e os pontos locais nas duas caixas. Um ponto anterior ainda pode transmitir força por mais um passo. A base mantém a correção acumulada com o piso mesmo quando a coluna se desfaz. A correção de posição da pilha é calculada em deslocamentos locais para reduzir o erro de arredondamento longe da origem. O histórico ocupa 84 bytes por par de polígonos antes do alinhamento do alocador. Cada corpo do Box2D guarda ainda dois vetores e uma marca de validade, cerca de 20 bytes com alinhamento de quatro bytes.

| Erro máximo por componente no computador | Anterior | Atual |
|---|---:|---:|
| Velocidade de `High2` | 1,6503 px/s | 0,00148 px/s |
| Velocidade de `Cargo2` | 0,35623 px/s | 0,00132 px/s |
| Posição de `Fresh2` após trocar o meio | 0,0828 px | 0,00142 px |
| Velocidade de `Fresh2` após trocar o meio | 0,3491 px/s | 0,00151 px/s |
| Velocidade angular de `Layer3` com GodotPhysics3D | 0,00862 rad/s | 0,000016 rad/s |

Os valores atuais foram arredondados para cima. No passo 34, a referência de `Layer3` gira a +0,00846 rad/s em Z. No passo 35, inverte para −0,00548 rad/s. O comparador verifica o sentido nos três eixos de `Layer3` e `Fresh3` quando a velocidade angular ultrapassa a resolução de 1/65.536 rad/s.

A [terceira variante](../tests/fixtures/branch_physics/middle/repeat.gd) usa GodotPhysics3D e retira a caixa três vezes, com intervalo de 20 passos. A primeira remoção ocorre a partir do passo 2 e a última reposição precisa caber nos 60 passos. A suíte cobre todas as 171 combinações de um a dezoito passos sem apoio. O teste compara a queda do topo com a velocidade anterior, o amortecimento e a gravidade enquanto houver separação vertical em relação à base. Na varredura mais longa o topo pode bater diretamente na base. Nesse caso, continuam valendo as comparações de todos os componentes e do sentido do movimento e da rotação.

O [solver de pilhas em pixels](../platforms/godot/dynamics/pixel_stack.h) mantém os centros, as velocidades e os impulsos nas unidades do GodotPhysics2D entre passos. Ele projeta os [vértices transformados](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_2d/godot_shape_2d.h) antes de escolher a face, preserva a ordem em empates e invalida os pontos quando a colisão é desativada. A [integração](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_2d/godot_body_2d.cpp#L605-L616) soma a correção de posição à velocidade no fim de cada passo. A [correção no centro de massa](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_2d/godot_body_pair_2d.cpp#L561) só atua acima de 0,001 px/s.

A seleção é automática por ilha. Exige retângulos centrados, sem juntas, restituição, esteiras ou CCD, com contato de apoio e rotação livre nos corpos móveis. A ponte usa mais bits fracionários para gravidade, amortecimento e atrito sem chamadas JS adicionais. As demais ilhas mantêm a resolução em metros com os campos em Q16.16. O Box2D continua responsável pela detecção de contatos, pelo repouso e pela publicação do estado.

No perfil GodotPhysics3D, a caixa pode voltar inclinada e tocar o apoio com uma quina ou uma aresta. Para as pilhas quase verticais, o [adaptador do Bullet](../platforms/godot/dynamics/sliding_face.h) subtrai os extremos dos [intervalos projetados](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_3d/godot_shape_3d.cpp#L289-L298) em cada eixo candidato, identifica o [tipo de apoio da caixa](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_3d/godot_shape_3d.cpp#L308) e recorta os pontos de contato. Até π/4, o [integrador](../platforms/godot/dynamics/contacts.h) usa os mesmos polinômios no computador e na S31. Uma operação de multiplicação e soma fundidas preserva o resíduo do termo quadrático do cosseno. Para rotações a partir de 0,2 rad, o seno inclui termos até a potência 11. Essa mudança corrige a rotação residual da base nas fases 4 e 7 com treze passos de ausência. Em uma colisão oblíqua, uma diferença de um bit na rotação pode mudar qual ponto volta a transmitir o impulso.

| Primeira remoção e duração da ausência | Erro máximo na coluna | Antes | Agora |
|---|---|---:|---:|
| Passo 3, três passos | Velocidade 2D | 26,29482 px/s | 0,00153 px/s |
| Passo 3, três passos | Velocidade angular 3D | 0,15546 rad/s | 0,000016 rad/s |
| Passo 4, quatro passos | Velocidade 2D | 28,29500 px/s | 0,00152 px/s |
| Passo 4, quatro passos | Velocidade angular 3D | 0,000363 rad/s | 0,000016 rad/s |
| Passo 3, cinco passos | Velocidade 2D | 0,14052 px/s | 0,00153 px/s |
| Passo 3, cinco passos | Velocidade angular 3D | 0,181498 rad/s | 0,000016 rad/s |
| Passo 12, seis passos | Velocidade angular 3D | 0,595986 rad/s | 0,000016 rad/s |
| Passo 3, sete passos | Velocidade 2D | 32,76274 px/s | 0,00153 px/s |
| Passo 3, sete passos | Velocidade angular 3D | 0,876027 rad/s | 0,000016 rad/s |
| Passo 10, dez passos | Velocidade 2D | 69,17994 px/s | 0,00153 px/s |
| Passo 10, dez passos | Velocidade angular 3D | 0,360330 rad/s | 0,000016 rad/s |

Os máximos da tabela foram arredondados para cima. Nas 171 combinações e três cadências, os maiores erros na coluna foram inferiores a 0,001587 px/s de velocidade linear em 2D e a 0,000016 rad/s de velocidade angular em 3D. Os limites em 2D para a coluna com troca do meio continuam em 0,003 px, 0,003 px/s, 0,00004 rad e 0,00004 rad/s.

Cada sequência da terceira variante compara 14.040 componentes menos 54 por passo de ausência em cada cadência. Somando as três variantes, o BranchLab executa 528 comparações de trajetórias no computador e verifica 7.227.576 componentes. Um [teste de estresse](../tests/complex_physics.js) reinicia apenas o contador de eventos a cada 20 passos e mantém o mesmo mundo por 260 trocas de apoio em cada perfil 3D. Ele verifica a remoção, a identidade dos novos nós e a presença de valores finitos, inclusive ao atravessar a volta da geração de 8 bits do Jolt. A comparação numérica com o Godot cobre os primeiros 60 passos de cada cenário.

A tabela mostra o maior erro de posição por componente no computador, em milímetros, na variante que substitui o topo.

| Corpo | GodotPhysics3D anterior | GodotPhysics3D atual | Jolt anterior | Jolt atual |
|---|---:|---:|---:|---:|
| High3 | 8,062 | 0,073 | 6,006 | 0,015 |
| Cargo3 | 8,127 | 0,015 | 2,035 | 0,015 |
| Fresh3 | 0,015 | 0,015 | 0,653 | 0,016 |
| Hit3 | 173,122 | 0,012 | 51,653 | 0,013 |
| Overlap3 | 81,995 | 0,013 | 22,745 | 0,013 |

Em 2D, o erro de posição de `Hit2` caiu de 7,911 para 0,00134 px. Na variante que substitui o topo, o desvio máximo de posição de `High2` caiu de 0,07584 para 0,00151 px. O topo inverteu o movimento no passo 6 nos dois motores. Ainda falta verificar combinações de apoios inclinados, juntas, restituição e detecção contínua de colisão em pilhas ramificadas.

Execute `.venv/bin/python tests/complex_physics.py --branch` ou o teste CTest `branch_physics`. Com `--s31 build/branch-lab`, o comando gera os diagnósticos `GodotPhysics3D/GBranchLab` e `JoltPhysics/GBranchLab` para o cartão SD. Os diagnósticos da caixa do meio usam os mesmos nomes dentro de `middle/`. Em `repeat/GodotPhysics3D/GBranchLab`, o teste remove o apoio nos passos 3, 23 e 43 e o repõe nos passos 8, 28 e 48. Instale uma variante por vez.

Para reproduzir uma fase, use `--replay FASE AUSÊNCIA` no lugar de `--branch`. A opção aceita `--s31` e gera apenas a variante escolhida. Para comparar todas as fases de uma faixa no computador, use `--sweep MÍNIMO MÁXIMO`. A varredura mantém as tolerâncias da suíte, lista os pares divergentes ao final e retorna erro se houver qualquer divergência.

A varredura `--sweep 5 10` passou de 57 para 69 aprovações em 69 combinações. Os 12 casos corrigidos fazem parte de `--branch`. Em `--replay 4 7`, o erro máximo de orientação da coluna 2D caiu de 0,00004556 para menos de 0,000016 rad. Na terceira reposição, `Layer2` muda de inclinação entre os passos 54 e 55 e `Fresh2` continua inclinada para o outro lado. Em `--replay 13 7`, o sinal da velocidade angular de `Fresh3` em X agora acompanha a referência, positivo no passo 22 e negativo no 23. Em `--replay 2 12`, a projeção dos vértices evita uma troca do eixo de contato que afetava a rotação de `Layer2` no passo 58.

A varredura `--sweep 14 18` passou de 6 para 15 aprovações em 15 combinações. Todas fazem parte de `--branch` com as tolerâncias originais. A última coluna indica as fases em que a simulação antes divergia do Godot.

| Passos sem apoio | Antes | Agora | Primeira remoção |
|---|---:|---:|---|
| 14 | 4/5 | 5/5 | 3 |
| 15 | 1/4 | 4/4 | 2, 3 e 4 |
| 16 | 0/3 | 3/3 | 2, 3 e 4 |
| 17 | 1/2 | 2/2 | 2 |
| 18 | 0/1 | 1/1 | 2 |

Em `--replay 2 15`, o topo 2D ainda cai a mais de 350 px/s no passo 58 e passa pela lateral do apoio. O solver testa os quatro eixos dos retângulos, recorta os segmentos pela tangente e percorre o restante da coluna a partir do piso quando o contato superior se torna lateral. O [limite de correção angular por impulso](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_2d/godot_body_2d.h) restringe o incremento positivo em 2D. Em [3D](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_3d/godot_body_3d.h), restringe o comprimento do vetor. Ambos usam π/8 por passo de integração para calcular esse limite.

Em `--replay 3 14`, a caixa envolvente do topo 3D alcança a da base antes do contato direto. O adaptador considera essa sobreposição na ordem de resolução. Nas colisões profundas ou inclinadas, testa até [15 eixos de separação](https://github.com/godotengine/godot/blob/6b1d9928d/modules/godot_physics_3d/godot_collision_solver_3d_sat.cpp#L1069-L1115). Se o apoio voltar enquanto o topo toca a base, podem coexistir dois apoios ou três pares móveis formando um triângulo. Em `--replay 3 16`, a ordem desses pares e do contato com o piso altera a rotação no passo 60. O integrador arredonda o termo de correção relativo do seno antes de multiplicá-lo pelo ângulo.

Em `--replay 2 18`, o arredondamento das quatro componentes do quaternion em Q16.16 afetava a rotação de `Fresh3`. A [ponte JS](../platforms/godot/dynamics/bridge.js) divide pelo quadrado da norma ao extrair os ângulos, tanto na leitura sob demanda quanto na atualização em lote, com as mesmas quatro leituras nativas.

Na S31, a variante com troca do meio após um passo passou nos 60 passos dos dois perfis na medição anterior. Cada captura mostra o erro máximo de posição por corpo. A tabela distingue essas medições das anteriores, feitas com outros binários.

| Medição na S31 | Maior erro em 2D | GodotPhysics3D | Jolt |
|---|---:|---:|---:|
| Topo, anterior | 0,075843 px | [0,073 mm](images/physics-s31-branch-godot.png) | [0,016 mm](images/physics-s31-branch-jolt.png) |
| Meio, anterior | 0,082764 px | [0,073 mm](images/physics-s31-middle-godot.png) | [0,020 mm](images/physics-s31-middle-jolt.png) |
| Meio, um passo | 0,007935 px | [0,073 mm](images/physics-s31-recover-godot.png) | [0,020 mm](images/physics-s31-recover-jolt.png) |

Na [S31 com três passos sem apoio](images/physics-s31-gap.png), o diagnóstico exibiu o erro máximo por componente de velocidade linear 2D e velocidade angular 3D. Nos 60 passos, os três corpos da coluna ficaram em até 0,001524 px/s e 0,000015 rad/s nos valores exibidos com seis casas. As outras pilhas têm limites próprios. Em `High3`, por exemplo, o desvio angular chegou a 0,000921 rad/s. Todos os componentes passaram nas respectivas tolerâncias. Este ensaio mede trajetórias. Para medir a taxa de quadros em jogo, use o benchmark de carga.

Na [S31 com cinco passos sem apoio](images/physics-s31-gap5.png), a primeira remoção ocorreu no passo 3. Nos 60 passos, os maiores erros exibidos na coluna foram 0,001522 px/s e 0,000015 rad/s. Essa medição precede a mudança do polinômio de seno.

Na [S31 com sete passos sem apoio](images/physics-s31-gap7.png), a primeira remoção também ocorreu no passo 3. O primeiro ensaio divergiu no passo 32 em `Fresh2`. A [implementação de seno da placa](../platforms/godot/dynamics/port.cpp) agora soma a correção de ângulos pequenos diretamente ao ângulo, evitando arredondar primeiro o fator próximo de um. O maior erro de velocidade na coluna 2D caiu de 0,098987 para 0,001525 px/s. Em 3D, o erro angular exibido ficou em até 0,000015 rad/s. Os 60 passos passaram com `C3D_DYNAMICS_OPT=2`.

Os testes de sete passos com a [primeira remoção no passo 4](images/physics-s31-gap7-phase4.png) e [no passo 13](images/physics-s31-gap7-phase13.png) passaram na S31 com 26 corpos e 60 passos por teste. Os máximos exibidos na coluna foram 0,001518 e 0,001522 px/s, respectivamente, e 0,000015 rad/s em ambas as fases. Essas capturas precedem o ajuste de projeção dos vértices 2D para quedas de doze passos.

Na [S31 com doze passos sem apoio](images/physics-s31-gap12-phase2.png), o primeiro teste da fase 2 ultrapassou a tolerância de velocidade vertical de `Layer2` no passo 58. O [cálculo de atan2 na placa](../platforms/godot/dynamics/port.cpp) agora recupera o resíduo da divisão ao calcular ângulos pequenos. O maior erro de velocidade de `Layer2` caiu de 0,004360 para 0,001474 px/s. Os 60 passos passaram antes da alteração do integrador 3D para treze passos.

Na [S31 com treze passos sem apoio](images/physics-s31-gap13-phase7.png), a primeira remoção ocorreu no passo 7. Os 26 corpos passaram nos 60 passos com o integrador atualizado e `C3D_DYNAMICS_OPT=2`. Na coluna, os maiores erros exibidos foram 0,001739 px/s de velocidade linear 2D e 0,000015 rad/s de velocidade angular 3D.

As medições seguintes usam o mesmo `world.bin` com `C3D_DYNAMICS_OPT=2` no SD da S31. Cada execução compara os 26 corpos por 60 passos. Os máximos exibidos abaixo consideram apenas `Root`, `Layer` e `Fresh`, arredondados a seis casas. A varredura das 171 combinações foi feita no computador.

| Passos sem apoio | Primeira remoção | Erro de velocidade 2D | Erro de velocidade angular 3D |
|---|---:|---:|---:|
| [15](images/physics-s31-gap15-phase2.png) | 2 | 0,001517 px/s | 0,000016 rad/s |
| [16](images/physics-s31-gap16-phase3.png) | 3 | 0,001518 px/s | 0,000015 rad/s |
| [18](images/physics-s31-gap18-phase2.png) | 2 | 0,001747 px/s | 0,000015 rad/s |

O pacote local inclui o renderizador de 45.120 bytes, os cabeçalhos e as relocações. As duas compilações excedem a cota de 512 KiB da Loja. A folga considera o orçamento de 1 MiB usado na validação do pacote local.

| Compilação do BranchLab | Imagem de física | Arquivo de física | Soma com renderizador | Folga do pacote local |
|---|---:|---:|---:|---:|
| Padrão | 489.836 B | 495.144 B | 540.264 B | 508.312 B |
| `C3D_DYNAMICS_OPT=2` | 527.772 B | 533.080 B | 578.200 B | 470.376 B |

```bash
C3D_S31_IMAGE_KIB=1024 C3D_DYNAMICS_OPT=2 .venv/bin/python tests/complex_physics.py --branch --s31 build/branch-lab
C3D_S31_IMAGE_KIB=1024 C3D_DYNAMICS_OPT=2 .venv/bin/python tests/complex_physics.py --replay 4 7 --s31 build/branch-gap7
.venv/bin/python tests/complex_physics.py --sweep 14 18
C3D_S31_IMAGE_KIB=1024 C3D_DYNAMICS_OPT=2 .venv/bin/python tests/complex_physics.py --replay 3 16 --s31 build/branch-gap16
```

## Como medir

Para executar os onze testes de física sem placa, habilite a opção abaixo em um ambiente com o SDK e o toolchain da S31. Um teste exporta pelo diálogo do editor em modo headless, nove comparam as cenas com o Godot e um confere a matriz com a ClassDB instalada.

```bash
cmake -S . -B build/physics-tests -DPython3_EXECUTABLE="$PWD/.venv/bin/python" -DC3D_TEST_GODOT_DYNAMICS=ON
ctest --test-dir build/physics-tests -L s31 --output-on-failure
```

O [teste funcional](../tests/godot_dynamics.py) abre os projetos originais no Godot, exporta ZIPs, roda o lint e compara seis amostras de cada cena com o módulo nativo do host. Verifica repouso, congelamento, retirada da máscara, consultas, contagem de sinais e sentido da dobradiça. O teste de [geometria nativa](../tests/dynamics_native.js) também cobre descarte e reutilização de corpos.

```bash
.venv/bin/python tests/physics_load.py 2 --seconds 60
python3 ../CelerOS/tools/celerctl.py devices -l
python3 ../CelerOS/tools/celerctl.py -p "$PORT" apps install --sd --run build/dynamics/load2/GDualMeter
```

Escolha a porta atual da S31 em `PORT`. O pacote usa a pasta de teste GDualMeter no cartão. O comando de instalação sincroniza essa pasta inteira. Troque o número para medir outras quantidades por dimensão. O teste aquece por cinco segundos e exibe frequência, quadros por segundo, tempo de renderização com espera do painel, p95, maior intervalo, flags do último quadro e entradas na área. Dois toques encerram o teste. A tela é 1024 × 600 com rasterização em 512 × 300.

Acrescente `--serial` a `physics_load.py` para executar os motores em sequência com a mesma imagem nativa. A tela inclui os campos `f` para flags do renderizador, `h` para entradas e `j` para o número de passos em paralelo, incluindo o aquecimento. A cena mantém uma bola e uma porta em movimento. Os demais corpos têm repouso automático desabilitado e podem estabilizar sobre o chão. A contagem exclui áreas e corpos estáticos.

O segundo ensaio, `.venv/bin/python tests/physics_s31.py --short`, gera `build/dynamics/C3DPhysics`. Ele desliga o repouso, aumenta a quantidade de caixas e desenha marcadores apenas quando mudam. Mede iterações por segundo e custo do solver. As iterações não medem FPS de uma cena 3D. Três execuções de 60 segundos com 16 + 16 caixas deram 60,0 Hz e 7,00 a 7,02 ms por passo nessa versão inicial. O teste com malhas e scripts é o que determina o orçamento do jogo.

No mesmo firmware de jogos, `tests/physics_s31.py --short --min 16 --max 16 --modes 0` mediu 2,97 ms por passo com 209 passos paralelos, incluindo aquecimento. Com `--serial`, foram 3,95 ms e zero passos paralelos. Ambos registraram 60,0 Hz e 32 de 32 corpos em contato. São amostras curtas de 2,5 segundos. O pico de 337 KiB soma os máximos solicitados aos dois alocadores e exclui a sobrecarga dos blocos, o estado estático e a pilha.


## Medições na Guition S31 a 320 MHz

O [histórico em CSV](godot-physics-s31.csv) separa as revisões para que a evolução do renderizador e da ponte não seja confundida com um ganho da física em paralelo. Em `before_snapshot`, cada passo copiava todos os componentes dos corpos. A fase `snapshot` compara componentes antes da transferência. A fase `owned` também elimina consultas de propriedades em cenas controladas pelo solver. A fase `fields` já inclui os campos de áreas. Todas essas revisões usaram física sequencial e renderização nos dois núcleos.

Com 4 + 4 corpos em 12 s, a leitura seletiva elevou a apresentação de 6,68 para 22,95 FPS. Com 3 + 3 em 60 s, a troca de `-Os` por `-O2` na fase `owned` elevou a média de 24,15 para 34,85 FPS. O p95 permaneceu em 44 ms. Com 2 + 2 em `-Os`, a média atingiu 45,56 FPS com p95 de 22 ms, mas houve uma pausa de 240 ms. O alvo de 30 FPS equivale a 33,33 ms por quadro. A média não garante regularidade.

Na fase `jobs`, com a mesma cena, o mesmo firmware e o mesmo `world.bin`, a execução de 3 + 3 em 60 s deu 59,99 Hz e 46,38 FPS em série, contra 60,00 Hz e 46,36 FPS em paralelo. Ambas tiveram 96 entradas na área e p95 de 22 ms. Os piores intervalos foram 44 e 43 ms respectivamente. O tempo por passo diminuiu no teste isolado de 16 + 16. A comparação direta não mostrou ganho de FPS com 3 + 3.

### Referência anterior com JOB1 e sincronização por nó

| Corpos 2D + 3D | Duração | Física | FPS | p95 entre quadros | Maior intervalo |
|---|---:|---:|---:|---:|---:|
| 2 + 2 | 12 s | 59,98 Hz | 46,40 | 22 ms | 24 ms |
| 3 + 3 | 60 s | 60,00 Hz | 46,36 | 22 ms | 43 ms |
| 4 + 4 | 12 s | 59,98 Hz | 46,31 | 22 ms | 41 ms |
| 4 + 4 | 60 s | 60,01 Hz | 23,18 | 44 ms | 65 ms |
| 5 + 5 | 12 s | 59,95 Hz | 23,20 | 44 ms | 45 ms |
| 6 + 6 | 12 s | 59,98 Hz | 17,41 | 65 ms | 86 ms |
| 7 + 7 | 12 s | 59,98 Hz | 11,58 | 87 ms | 108 ms |
| 8 + 8 | 12 s | 59,95 Hz | 23,20 | 44 ms | 45 ms |

A carga inclui geometria, scripts e esperas de apresentação. A taxa de quadros não variou de forma monotônica. As cenas de 5 + 5 até 8 + 8 ficaram abaixo de 30 FPS e a de 7 + 7 ficou mais lenta que a de 8 + 8. São observações individuais de cenas específicas, sem limite fixo no exportador. O CSV registra os contadores de paralelismo, entradas e a duração de cada ensaio.

Na repetição de 4 + 4 por um minuto, a taxa média de apresentação caiu para 23,18 FPS. Nessa versão, a maior carga que atingiu as duas médias em um ensaio de 60 s foi 3 + 3. Mesmo nesse caso, um quadro ultrapassou 33,33 ms. Para dimensionar um jogo, repita o teste com seus scripts, malhas, tipos de contato e quantidade de objetos em movimento.

### Pacotes, troca assíncrona e áreas alteradas

O [CSV da ponte](godot-physics-bridge.csv) separa seis revisões na mesma Guition S31. A primeira linha usa a árvore por nó. A segunda agrupa poses. A etapa `s31` inclui as extensões escalares comuns aos dois núcleos e a restauração SIMD da camada de fundo. A etapa `pipeline` sobrepõe a simulação à espera da troca do painel. A etapa `tiles` limita a restauração das malhas à cobertura alterada. A revisão final também evita transferir argumentos de força e torque que a operação não consome.

Em 8 + 8 com instrumentação, a sincronização por nó demandava 35,60 chamadas ao mundo por passo e 33,32 comandos de pose e canvas por quadro. O pacote reduziu essas parcelas para 4,68 e 2,00. Esses dois comandos iniciam o canvas e aplicam o lote. Ainda há a geração do pacote e sua leitura e gravação. A coluna `bridge_calls_per_frame` inclui essas operações e as chamadas ao mundo. Com apresentação assíncrona, foram 11,03 chamadas por quadro, com 160 bytes de poses em média. A coluna `screen_ms` mede a chamada de tela, incluindo a espera que restar pelo buffer. O valor 55 das flags confirma uso dos dois pintores, troca, área de trabalho externa e SIMD no último quadro. O contador de passos paralelos inclui o aquecimento.

Use `--detail` para ver tempos médios, chamadas e bytes por quadro. A instrumentação adiciona trabalho, em especial na ponte antiga. Use `--legacy` para desabilitar os pacotes e `--serial` para medir os solvers em sequência. Na carga padrão (`contact`), os corpos extras permanecem acordados e podem estabilizar em contato. Com `--active`, cada par extra recebe um impulso vertical por segundo, em passos alternados. Os corpos passam parte do tempo no ar. O custo das duas cargas difere porque o solver precisa resolver os contatos com o piso.

```bash
.venv/bin/python tests/physics_load.py 10 --seconds 60
.venv/bin/python tests/physics_load.py 12 --seconds 60 --active
.venv/bin/python tests/physics_load.py 8 --seconds 15 --detail
```

O teste de regressão compara os sinais e estados da ponte por nó e da ponte por pacote, a 30 e 60 FPS. A verificação `C3D_VERIFY_POSES=1` compara pixel a pixel 60 quadros em dois buffers com uma pintura completa, incluindo imobilidade, saída do campo visual e perda da retenção. Ela foi executada na exportação da cena mista e nas cenas de carga de 8 a 16, 18, 20 e 21 pares.

#### Referência anterior à mudança de memória das tarefas

Cada linha usa 5 s de aquecimento e 60 s de medição sem contadores detalhados. Tela de 1024 × 600 com 3D em 512 × 300, canvas na resolução da tela, câmera fixa e uma dobradiça. As duas dimensões estão ativas durante a partida. A frequência vem do relógio de milissegundos e do número de passos concluídos. A apresentação é contada pelas chamadas de quadro bem-sucedidas. Os valores são médias com arredondamento a duas casas.

| Carga | Corpos 2D + 3D | Física | FPS | p95 entre quadros | Máximo |
|---|---:|---:|---:|---:|---:|
| Contato | 10 + 10 | 59,99 Hz | 32,87 | 33 ms | 51 ms |
| Contato | 11 + 11 | 60,00 Hz | 28,86 | 44 ms | 55 ms |
| Impulsos | 12 + 12 | 60,00 Hz | 31,71 | 35 ms | 52 ms |
| Impulsos | 13 + 13 | 60,00 Hz | 30,04 | 36 ms | 56 ms |
| Impulsos, repetição | 13 + 13 | 59,98 Hz | 30,00 | 36 ms | 54 ms |
| Impulsos | 14 + 14 | 60,01 Hz | 28,00 | 44 ms | 57 ms |

Todos os ensaios da tabela registraram 96 entradas na área e cerca de 3.900 passos em paralelo, incluindo o aquecimento. A maior carga a aproximadamente 60 Hz e 30 FPS médios foi 20 corpos dinâmicos com contatos persistentes e 26 com impulsos periódicos. Na segunda carga, 24 corpos deixam alguma margem na média. O p95 acima de 33,33 ms indica quedas pontuais. A contagem de corpos por si só é insuficiente para prever o custo de cenas com outras formas, malhas, scripts e distribuição de contatos.

Uma medição separada de 12 + 12 com captura de tela durante a simulação teve pico de 138 ms. O capturador lê por faixas e pode misturar quadros. A tabela usa o ensaio sem captura durante a medição, com leitura do resultado pelo log do aplicativo. A imagem abaixo foi capturada com o último quadro parado após a medição.

![Cena com 12 corpos 2D e 12 corpos 3D na S31](images/physics-s31-12x12.png)

### Contatos paralelos e memória das tarefas

Os [resultados da S31](godot-physics-contacts.csv) separam o tipo de pilha, as iterações originais e o caminho especializado. O contador de contatos é a quantidade média de pontos por passo, sem incluir as linhas de atrito. As linhas sem tempos por etapa foram medidas sem a instrumentação detalhada. Em todos os testes da cena mista, cada N inclui a bola 2D ou a porta 3D. O chão, as áreas e outros objetos fixos ficam de fora.

A pilha em RAM LP foi o primeiro obstáculo. Com 12 + 12 e o mesmo módulo original, o Box2D levou 9,22 ms por passo no segundo núcleo com essa pilha. Na execução sequencial, levou 0,60 ms. Pedir apenas memória com o atributo SIMD excluía a reserva de DMA e impedia criar as tarefas. A seleção de RAM interna com DMA permitiu usar os dois núcleos, com 0,90 ms de Box2D já em 21 + 21.

#### Comparação com o Bullet original

Na mesma imagem de jogos e no mesmo pacote de 51 + 51, apenas a opção `--stock-contacts` mudou. Cada ensaio teve 5 s de aquecimento e 11 s de medição com `--detail`. O tempo de detecção variou entre 2,90 e 2,92 ms. O original excedeu o orçamento por quadro e atingiu o limite de passos de recuperação. Por isso, a variação de FPS supera a redução percentual no tempo do solver.

| Variante | Pontos por passo | Iterações | Resolução | Bullet completo | Física | FPS |
|---|---:|---:|---:|---:|---:|---:|
| Originais | 200 | 5,85 ms | 10,04 ms | 14,16 ms | 58,45 Hz | 7,31 |
| Especializadas | 200 | 1,43 ms | 5,57 ms | 9,78 ms | 60,00 Hz | 30,23 |

Na comparação de estados na própria S31, os 3.744 valores Q16.16 coincidiram entre as duas execuções de 120 passos. A tarefa auxiliar processou 5.384 contatos e o SIMD carregou 5.384 linhas nessa comparação. No ensaio de desempenho com 51 + 51, cada núcleo resolveu 100 pontos por passo. O hart 1 usou XespV para carregar 100 linhas alinhadas entre normais e tangentes. A redução de cerca de 76% nas iterações e 31% no Bullet completo inclui a especialização escalar, a organização dos dados e o paralelismo. Esses números não isolam o efeito do SIMD.

#### Limite da cena mista

Cada medição teve 5 s de aquecimento e 60 s sem contadores detalhados, com 60 passos por segundo configurados no projeto. O critério é a média de pelo menos 30 FPS com a física a aproximadamente 60 Hz. A S31 apresentou a cena em 1024 × 600, com 3D em 512 × 300, câmera fixa, canvas em resolução nativa e repouso automático desativado nas cargas extras. Em ambos os ensaios, a bola e a porta recebem impulsos. No ensaio de impulsos periódicos, cada par adicional recebe também um impulso por segundo, em passos distribuídos. Há menos contatos simultâneos com o chão enquanto os corpos estão no ar.

| Carga | Corpos 2D + 3D | Física | FPS | p95 entre quadros | Máximo |
|---|---:|---:|---:|---:|---:|
| Contatos | 51 + 51 | 59,99 Hz | 30,53 | 35 ms | 54 ms |
| Contatos, repetição | 51 + 51 | 60,00 Hz | 30,76 | 34 ms | 37 ms |
| Contatos | 52 + 52 | 60,00 Hz | 28,95 | 45 ms | 48 ms |
| Impulsos periódicos | 57 + 57 | 60,01 Hz | 31,20 | 34 ms | 43 ms |
| Impulsos periódicos | 58 + 58 | 60,00 Hz | 29,73 | 35 ms | 51 ms |

A maior carga aprovada foi de **102 corpos com contatos persistentes** e **114 com impulsos periódicos**. O p95 dos casos que passaram ficou em 34 a 35 ms. Há quadros acima de 33,33 ms e pouca margem para lógica adicional. As medições são específicas desta cena. Empilhamento de corpos 3D, atrito extra, juntas compartilhadas, outras malhas e mais scripts mudam o custo. Para reproduzir as cargas, gere um pacote de cada vez e instale a pasta GDualMeter correspondente.

```bash
.venv/bin/python tests/physics_load.py 51 --seconds 60
.venv/bin/python tests/physics_load.py 52 --seconds 60
.venv/bin/python tests/physics_load.py 57 --seconds 60 --active
.venv/bin/python tests/physics_load.py 58 --seconds 60 --active
.venv/bin/python tests/physics_load.py 51 --seconds 11 --detail --stock-contacts
.venv/bin/python tests/physics_load.py 51 --seconds 11 --detail
```
