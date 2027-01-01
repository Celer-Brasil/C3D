# Addons do VaelGo no exportador C3D

O perfil 3D da S31 cobre partes dos oito pacotes de [godot-addons](../../godot-addons) e de cinco dependências de execução do VaelGo. As ferramentas de editor ficam no Godot. As tabelas descrevem o que cada conversor leva ao dispositivo. O jogo completo, seus gerenciadores e a persistência de partidas ficam fora dos exemplos.

## APP1 na Guition S31

O exportador reconhece os componentes da cena e seleciona APP1 automaticamente. Tanto a prévia quanto o aplicativo usam o [controlador C++](../platforms/godot/addon_app.cpp). O [compilador](../platforms/godot/addon_app.py) transforma iluminação, câmera, animações, colisões e InputMap em constantes. Cada ZIP de exemplo contém apenas `app.json` e `main.clrn`. O módulo tem uma entrada, `core_app`, e inclui as receitas procedurais e os dados dos modelos. O CelerOS registra `app heap Duktape=0`. O verificador de manifesto ainda usa Node no computador.

Cenas com a árvore 2D ou física Bullet usam o caminho [APP1 com GDNC](godot-native-app.md). As onze cenas abaixo usam o controlador 3D do C3D. O suporte cobre os componentes e os recortes descritos aqui. O bootstrap, os saves e o mundo integral do VaelGo ficam fora desses testes.

- Para instalar o conjunto, extraia as pastas de `build/VaelGo-APP1-S31.zip` em `/sd/apps/` em uma S31 com APP1. Os ZIPs individuais ficam em `build/vael-app1/`. Use o SDK CelerOS atualizado para compilar.
- O toque funciona com o quadro APP1 básico. Com controle de personagem, arraste para andar e toque para agir. Dois dedos saem do jogo. Na câmera livre, arraste para orbitar, faça pinça para ampliar e toque para sair.
- Teclado e gamepad usam o sufixo opcional INP1 com permissão `input`. A placa precisa de um driver que publique no InputBus. O jogo lê o estado do gamepad e até 16 eventos HID em ordem por tick. O firmware só consome eventos quando o app pede e tem permissão. O mouse já chega pelo toque.
- A câmera, os efeitos e as animações continuam usando os parâmetros de autoria. A grade de VaelTerrain de 17 × 17 pontos serve ao herói, aos inimigos e à fauna. A altura segue a diagonal de cada par de triângulos. Ao chegar ao limite do recorte, o movimento desliza pela borda.
- Em Socalco, o portão da cerca usa o pivô original. A folha abre até 102° em 0,55 s e pode inverter no meio do movimento. Com `c3d_hero` a interação é automática. Use `c3d_interactive` para alterá-la em cada cerca e `c3d_range` para o alcance em metros. O colisor segmentado usa oito caixas alinhadas ao mundo para aproximar a folha em movimento.

```sh
.venv/bin/python tests/godot_addon_pack.py
.venv/bin/python tests/godot_addon_pack.py --scene Travessia
.venv/bin/python tests/godot_gate.py
```

Para rodar as comparações com os addons e as cenas do VaelGo em conjunto, configure o CMake com os repositórios vizinhos e o SDK disponíveis.

```sh
cmake -S . -B build/test-addons -DC3D_TEST_GODOT_ADDONS=ON -DPython3_EXECUTABLE="$PWD/.venv/bin/python"
ctest --test-dir build/test-addons -L addons -j 3 --output-on-failure
```

## Geradores compartilhados

O [adaptador](../examples/godot/addons/c3d/addon_bridge.gd) só carrega os componentes presentes na cena. O projeto pode usar o C3D sem instalar esses pacotes. Compile e instale pelo procedimento de cada addon antes de exportar. Uma extensão que não carrega no editor também impede a exportação.

| Addon | Entrada | Resultado na S31 |
| --- | --- | --- |
| Flora | `FloraTree3D` ou `FloraForest3D` | [Ramificação procedural no carregamento](godot-flora.md), com semente e variante |
| Grass | `GrassField3D` | Dispersão e paleta do addon num quadrado de 12 m. Até 104 lâminas e 24 flores, com vento, pisoteio e recuperação |
| Fence | `Fence3D` com curva | O mesmo `FenceKernel` produz tramos, portão interativo ou fixo e caixas de colisão. Cores simplificadas. Sem movimento das cordas |
| Rocks | `Rock3D` | `generate_mesh()` com perfil e semente, redução pelo meshoptimizer e caixa conservadora quando sólido. Sem depósitos e cascalho adicionais |
| Elements | `Elements3D` | Ciclo de 24 h, Sol, Lua, luz ambiente, gradiente do céu, vento, chuva e neve. A primeira luz direcional serve de Sol. A Lua ocupa outro espaço de luz |
| Fluid | `ShallowWater3D` ou `FluidDomain3D` | Grade de 9 × 9 com o mesmo cálculo de águas rasas do Godot ou onda analítica para profundidade uniforme. Sem APIC, fontes ou interação com corpos |
| Fauna | `site.gd` do godot-fauna com `kind = Range` | Até oito animais por área. O perfil Noetic compila as atividades e reações de cada espécie, lê os pontos de interesse e executa decisões, deslocamento e animação na placa |
| Puppet | `Puppet3D` sob `Skeleton3D` com malha irmã | O kernel seleciona 16 partes para a malha com pesos. As animações usam a hierarquia reduzida e os impactos flexionam o tronco e os braços. Em uma malha rígida, somente a raiz reage |

## Dados definidos em tempo de execução

O exportador lê a cena salva. Não executa os gerenciadores do jogo para descobrir conteúdo criado por scripts. Para esses casos, use metadados do Inspector.

- **Grama** usa `c3d_center` para escolher o ponto de amostragem no mapa. No script de grama do VaelGo são lidos `data/grass.json` e `data/grass.rg8`. Com VaelTerrain, o exportador consulta a grade de alturas do próprio jogo. Sem terreno, o campo é plano. O recorte fica fixo.
- Para marcar a grama, inclua a malha ou o personagem no grupo `grass_tramplers`. São aceitos os metadados `grass_radius`, `grass_strength` e, no terreno do VaelGo, `grass_max_height`. O perfil do VaelGo também reconhece o herói, os inimigos, a fauna e os moradores. O herói deixa marcas mais largas em corrida ou esquiva e deixa de pressionar a grama durante o salto.
- O [controle de pisoteio](../platforms/godot/grass_tracks.h) conserva só as quatro amostras por raiz usadas pelo filtro bilinear. Até 6.144 bytes por campo para essas amostras e 12 por participante. Sem participantes, o campo dispensa esse estado. A cada passo o controlador restaura a altura, aplica o vento e dobra a ponta de acordo com a maior pressão local. Movimentos acima de 2 m em um passo interrompem o rastro. A altura de referência é a da raiz próxima e a flexão usa uma lâmina triangular.
- A [referência do Godot](../tests/grass_reference.gd) amostra a imagem RGBA8 de `GrassField3D.tracks`. O [replay nativo](../tests/grass_tracks.cpp) compara as pontas de 128 lâminas por 150 passos com duas fontes, teleporte, perda de visibilidade e recuperação. A comparação isola o pisoteio sem vento e usa a flexão do perfil móvel.
- **Água** começa no canto inferior do nó. Defina `c3d_depth` em metros para uma onda analítica ou use o estado de águas rasas abaixo. Sem estado ou profundidade o domínio fica vazio. Mantenha Y vertical e escala unitária. O estado `paused` congela a superfície.
- **Fauna** usa o identificador de espécie de `data/content/wildlife.json` em cada território. Em outro projeto, forneça uma malha rígida em `c3d_mesh` e um cérebro em `c3d_brain`, por padrão `res://kernel/assets/<espécie>.noetic.ron`. A cor simples vem de `c3d_color`. Bioma usa uma esfera para isolar o movimento de dois coelhos.
- **Cercas e rochas** usam caixas alinhadas aos eixos do mundo. No modo 3D simples elas bloqueiam o personagem e com Bullet entram como formas estáticas. Em trechos diagonais podem ocupar mais espaço. Os alvos de redução são 240 faces para cerca, 96 para rocha, 80 para o animal genérico e 128 para cada modelo do catálogo. A topologia pode impedir a redução. O limite global da cena continua valendo.

### Calendário e clima

Use um `Elements3D` por cena. Atualize o script do godot-elements para a versão que orienta luzes fora da árvore. O [adaptador](../examples/godot/addons/c3d/elements.gd) consulta uma instância isolada do próprio `ElementsKernel` e chama a iluminação do addon. O relógio da cena original permanece intacto. Reserve dois dos seis espaços de luz para o Sol e a Lua.

- O perfil lê data, hora civil, localização, fuso, clima, semente, exposição e velocidade do relógio. O valor padrão de `time_scale = 72` faz um dia durar 20 minutos reais. Com zero, a hora fica fixa e a tabela do dia é omitida.
- O [compilador](../platforms/godot/elements.py) reduz 1.441 leituras, uma por minuto incluindo a extremidade final, a uma sequência de registros de 44 bytes. Preserva as mudanças de tempestade e seleciona amostras extras quando a interpolação ultrapassa os limites por canal. Na cena Mata foram 157 registros e 6.908 bytes de dados constantes.
- Na S31 o relógio avança a 30 Hz. A luz muda por minuto simulado e o cache difuso das malhas estáticas é recalculado no máximo uma vez por quadro. A relva do VaelGo acompanha o vento médio e as rajadas. A grama genérica conserva o vento configurado pelo autor. Chuva e neve usam a divisão de precipitação do Elements e são compostas antes da interface. O desenho limita cada tipo a 96 partículas e restaura os blocos afetados no próximo uso de cada buffer.
- O ciclo repete as 24 horas a partir de `start_hour`. A passagem ao próximo ciclo reinicia a previsão. Ficam de fora as mudanças sazonais após esse período, o céu volumétrico, relâmpagos, oclusão das gotas por telhados e acúmulo de neve no chão.

```sh
.venv/bin/python tests/godot_elements.py
.venv/bin/python tests/godot_elements.py --export
```

O [teste de referência](../tests/elements_scene.gd) usa luzes dentro da árvore do Godot. O [teste do C3D](../tests/elements.cpp) compara os dois relógios, a direção e a energia das luzes, o ambiente, o vento e as intensidades de chuva e neve. Os casos cobrem um dia automático, outro com tempestade e neve com relógio parado. A opção `--export` confere os quadros retidos contra repinturas completas e gera `build/elements/Clima.zip` com telemetria. Para permitir a inspeção rápida do ciclo, esse exemplo usa `time_scale = 1800`, ou 48 segundos reais por dia a 30 Hz.

### Fauna e Noetic

Recompile o godot-fauna com `tools/build.sh`. O exportador chama `export_agent` depois de criar o indivíduo com a semente e o lugar no grupo. Recebe a definição já interpretada do RON, as necessidades, os traços e o estado exato do gerador aleatório. O addon e o C3D compilam o mesmo `addons/godot_fauna/noetic.h` para o PCG32, as curvas de utilidade e a atualização do medo. O [compilador](../platforms/godot/fauna.py) gera tabelas de somente leitura por espécie. O [controlador](../platforms/godot/fauna.h) mantém 328 bytes de estado por animal no teste do host, além dos recursos gráficos.

- Em `site.gd`, configure `Range`, `species`, `seed_value`, `half_size` e `count`. Para testar necessidades iniciais use o dicionário `c3d_needs`, por exemplo `{"Hunger":98.0,"Thirst":20.0}`. Os demais pontos da cena fornecem alimento, água, abrigo e cobertura. A ordem na árvore é livre. Elements, quando presente, fornece a hora civil, a direção do vento para o olfato e a condição de tempestade durante a simulação.
- O relógio de 30 Hz executa o movimento e as etapas das atividades. Cada animal escolhe uma ação a cada três passos, com a fase distribuída pelo identificador. As necessidades usam a escala de 60 segundos por hora do Noetic do VaelGo. Sem Elements, esse também é o ritmo do relógio civil. O perfil cobre fome, sede, cansaço, medo, memória local, alarme, perseguição, mordidas e morte. O alvo de percepção é o personagem ou a câmera.
- Para as dez espécies do VaelGo, o catálogo seleciona modelo, dieta, cérebro e clipes. O exportador usa o redutor de esqueleto do Puppet e conserva entre 13 e 22 ossos. Repouso, caminhada e corrida têm 4, 7 e 7 poses interpoladas. `c3d_faces` regula a redução da malha compartilhada pelos animais de uma área. A aceleração, a virada e o afastamento vêm de `motion.tres`. A altura acompanha os triângulos da grade vertical de VaelTerrain. O corpo desliza contra os retângulos do controlador 3D simples.
- Use territórios locais. O perfil não importa automaticamente a população de todo o mapa. Há até 16 atividades e 8 reações por espécie, quatro locais de susto e uma marca segura por indivíduo. A simulação cobre adultos e não persiste relações, reprodução ou envelhecimento. Não inclui navegação volumétrica, regeneração de recursos, criação de carcaças ou ligação ao combate do herói. Membros finos perdem detalhe na redução.

Para comparar com a extensão instalada no VaelGo e gerar o aplicativo de teste, execute na raiz do C3D.

```sh
.venv/bin/python tests/godot_fauna.py
.venv/bin/python tests/godot_fauna.py --export
```

O [teste diferencial](../tests/vael_fauna.gd) grava dois replays de 900 passos com 12 animais. No primeiro, os corpos permanecem parados. No segundo, seguem as intenções da extensão original. O C3D recebe as mesmas posições para isolar as decisões das diferenças de colisão e movimento. O teste confere ações e reações, saúde, velocidade pretendida, necessidades e destinos. A tolerância dos destinos é de 16 mm devido à aproximação de seno e cosseno nas fugas e passeios. O segundo comando executa o movimento livre no host durante 360 quadros e gera `build/fauna/Fauna.zip` com telemetria para a S31.

### Águas rasas e rios

O Godot e o C3D compilam o mesmo `addons/godot_fluid/shallow_step.h`. O cálculo por volumes finitos usa o leito, as vazões e a altura da água. No C3D, duas matrizes de 81 elementos ocupam 1.944 bytes por domínio para estado e variações, além dos dados constantes e da geometria. A cada passo, o código atualiza as alturas e normais da malha sem criar objetos.

- Em `ShallowWater3D`, defina `c3d_water_state` como `PackedVector3Array` com 81 vetores de profundidade em metros e velocidades X e Z em m/s. Use o índice `9*z+x`. O leito opcional em `c3d_bed` é um `PackedFloat32Array` de 81 alturas locais em metros. A largura `c3d_width` vai de 0,5 a 16 m, com padrão de 4 m. `c3d_fixed_edges` conserva o estado inicial na borda. Desligado, reflete o fluxo nas paredes.
- Em `terrain/shallows.gd` do VaelGo, mantenha o nó na origem ao lado de VaelTerrain. O exportador lê `field.surface` ao redor do `c3d_center` do terreno. O padrão é 9 m de largura com bordas fixas e um passo espacial de 1 m. O [teste do rio](../tests/vael_river.gd) usa o centro `Vector3(55.5,42.,207.5)` e compara o recorte com a região correspondente da grade de 64 × 64 gerada pelo jogo.
- A grade é fixa e requer uma área submersa. Células iniciais precisam ter profundidade acima de 1 mm e até 8 m, com altura local do leito entre −6 e 6 m. O exportador rejeita escoamentos iniciais que exigiriam mais de quatro subpassos por tick. Se a corrente acelerar além desse limite durante a execução, o avanço da água fica menor que 1/30 s naquele tick. A superfície não acompanha a câmera nem altera a topologia ao secar.

## Recursos de jogo

A [extração](../examples/godot/addons/c3d/gameplay.gd) identifica os scripts e recursos originais. O [compilador](../platforms/godot/gameplay.py) gera estado e operações nativas somente para os componentes encontrados. O perfil de gameplay usa o controlador 3D do C3D. O teste de Bullet em APP1 cobre os geradores compartilhados separadamente.

| Addon | Dados aproveitados | Limite atual |
| --- | --- | --- |
| Phantom Camera | Host, camadas, prioridade, posição, FOV, pivô e enquadramento do CameraRig. Orbit e Conversation usam o tempo de transição e o alvo do diálogo. Um toque livre com Puppet aplica frequência e duração do emissor | Braço contra paredes em XY, aproximação de 24% na conversa. Sem os demais estados do herói ou ruído completo |
| LimboAI | BTPlayer de saudação e de reação a dano, LimboHSM de combate com as árvores de cada estado. Compila sequências, seletores, subárvores, AlwaysSucceed e os testes e ações usados por esses recursos | As condições de contexto dos moradores são resolvidas na exportação. A conversão de combate atende às cenas e tarefas do VaelGo. Não inclui uma máquina virtual para scripts arbitrários |
| Dialogue Manager | Compilador do addon, títulos, saltos, ciclos, variações de peso igual, substituições, até cinco respostas incondicionais e três linhas de texto por fala | Condições booleanas e igualdade resolvidas na exportação. Sem interpretador de expressões, dublagem ou tradução dinâmica |
| ControllerIcons | PNG do teclado e do controle selecionados pelo mapeador do projeto, até 64 px, com troca pelo último dispositivo ativo | Ícone de TextureRect ou Button em posição fixa. O botão não traz sua lógica de interface |
| Post Effect Stack | Efeito Valley do VaelGo, contraste, vibrância, sombras, realces e vinheta | Uma configuração por cena. Tabela de correções RGB565 de 8 KiB e vinheta por blocos de oito pixels antes da ampliação. O HUD preserva as cores originais |

### Configurar uma interação

1. No participante, defina `c3d_dialogue` com o recurso ou caminho `.dialogue`, `c3d_cue` com o título inicial e `c3d_range` com a distância em metros. Os padrões são `start` e 4 m. O participante precisa ter uma malha identificável. A distância usa o personagem ou a câmera quando não há personagem.
2. Para o BTPlayer, use `c3d_role` e um dicionário `c3d_state` com o contexto inicial. O mesmo dicionário fornece valores para as condições e substituições do diálogo.
3. Em `c3d_events`, associe o nome da operação e o argumento ao método sem parâmetros do script do participante. A cena de teste liga `tell:house_a_cook/start` a `on_start`. Operações de missão como `sign_quest`, `deliver_quest` e `draw_key:roof` exigem método explícito. A lógica da missão é responsabilidade desse método.
4. Para uma cena de teste isolada, `c3d_exclude_autoloads` na raiz recebe a lista dos autoloads dispensáveis. Cada exclusão aparece no relatório. Os exemplos removem `Game` e `VaelDebug` apenas da exportação. Usar código que depende dos símbolos excluídos continua sendo um erro.

Um toque ou Enter abre a conversa. Selecione a resposta diretamente na tela ou use as setas e Enter. No gamepad, use o direcional e A. Escape, B ou o botão Fechar encerram a conversa. Dois dedos encerram o app. Na cena Mata, a primeira ação recolhe a poção e a segunda abre a conversa.

### Combate com LimboAI

Na cena de teste, instancie `res://game/creatures/actor.tscn` do VaelGo. No filho `Body`, atribua um perfil de `res://game/creatures/enemies/`. A tradução é livre. Mantenha a escala unitária e a rotação nula. O personagem pode ser um `CharacterBody3D` com controle já exportável. Para testar sem o controlador do jogo, marque uma única malha com `c3d_hero = true`. O controle simples lê `c3d_hp`, `c3d_speed`, `c3d_reach`, `c3d_damage` e `c3d_stance` nessa malha. Os padrões são 100, 4,5 m/s, 2,3 m, 20 e 38.

O [leitor de recursos](../examples/godot/addons/c3d/limbo.gd) percorre o estado inicial, os 11 estados e suas árvores, a árvore OnHit, os perfis e o traçado dos rituais. O [compilador](../platforms/godot/combat.py) especializa as decisões por espécie, mantém a prioridade das tarefas e converte os prazos estáticos de ataque e recuperação em ticks. O [controle nativo](../platforms/godot/combat.h) mantém uma reserva de ataque por vez e libera a vez quando o golpe é interrompido. Até oito inimigos por cena, sujeitos ao orçamento de triângulos. Cada um pode definir os atrasos `c3d_wait`, `c3d_special_wait` e `c3d_rite_wait` em segundos e `c3d_night` para a condição inicial de luz.

Arraste para andar. Um toque fora da barra de comandos ataca o adversário mais próximo ao alcance. Os cinco botões da barra correspondem a F, Q, R, C e G no teclado e aos bits 1 a 5 de `Input.padState().buttons` no controle. O bit 0 executa o ataque normal. Segure C para agachar. Os avisos amarelos mostram arcos e trajetórias, o vermelho indica perigo e o verde indica zonas de resposta. Dois dedos saem do aplicativo.

O perfil de combate usa deslocamento no plano. O salto e a esquiva combinam as animações do herói com janelas de resposta. A flecha segue em linha reta. Ficam de fora a integração com as táticas de grupo do Noetic, o controlador completo do herói, os efeitos audiovisuais do jogo, o inventário e a progressão. Os avisos são desenhados sobre a imagem e podem aparecer à frente de obstáculos.

```sh
.venv/bin/python tests/godot_limbo.py
.venv/bin/python tests/godot_limbo.py --export
```

A [referência Godot](../tests/limbo_reference.gd) executa o LimboAI original a 30 Hz em quatro situações por perfil. O [replay C++](../tests/limbo.cpp) compara o estado, o golpe e o contador a cada um dos 90 ticks de cada situação. As posições são fixas para isolar a decisão da física. Com a câmera fixa, a arena conserva o fundo com profundidade e repinta as regiões cobertas pelos personagens, avisos e barras alteradas. O custo adicional é de 600 KiB de PSRAM. A verificação percorre os dois buffers nas escalas 2×, 4× e 6×. Há testes separados de disputa pela vez, interrupção, comandos e recuperação de passos. A opção `--export` cria `build/limbo/Arena.zip` e `build/limbo/Ritos.zip` e compara os quadros com pintura integral e retida no computador. Em Ritos, o teste usa a dica e o aviso do próprio recurso de ritual da Bruxa do Bosque. A defesa durante o aviso interrompe a preparação e causa dano de retorno. Esses testes não garantem paridade de trajetórias, dano ou comportamento de cada ritual.

### Puppet e animação

No controlador 3D, use uma malha com Skin e `Puppet3D` como filhos diretos do mesmo `Skeleton3D`. A malha precisa ter transformação local identidade. Mantenha a escala do esqueleto uniforme e positiva. Defina `c3d_faces` na malha para ativar a redução e mantenha `c3d_rest_pose` desligado. Mantenha o AnimationPlayer do modelo com a raiz das trilhas apontando para o esqueleto correto. A amostra [Mata](../tests/vael_addons.gd) usa o cozinheiro original do jogo.

O [conversor](../examples/godot/addons/c3d/puppet.gd) consulta o `PuppetKernel` instalado no projeto para obter a relação entre ossos e partes físicas. O construtor de rigs da C3D agrupa os pesos dos ossos omitidos no ancestral mantido mais próximo. Cada vértice usa a maior influência resultante. O conversor amostra as orientações globais da animação original e reconstrói as rotações locais dos 16 ossos. O modelo leva as chaves compactadas e o runtime interpola a pose a cada passo de 30 Hz. O repouso usa 4 chaves/s, a conversa usa 10 e as ações usam 15. A duração dos clipes é arredondada ao intervalo de amostragem. O controlador dirige o deslocamento horizontal na corrida, no salto e na esquiva.

O [compilador](../platforms/godot/puppet.py) calcula a inércia a partir das massas e posições dos corpos. O [runtime](../platforms/godot/puppet.h) aplica molas angulares limitadas na coluna, no pescoço, nos braços e nas mãos. Nos combatentes o impulso depende da perda de vida e do perfil de `game/core/puppets.gd`. Nos personagens fora do combate, um toque livre gera o impulso. A reação parcial mantém a base e os pés na animação original. O perfil cobre flexão em um eixo e não simula as colisões, quedas ou recuperação de corpo inteiro do Jolt.

A [arena](../tests/limbo_scene.gd) usa o herói do VaelGo. O perfil dos inimigos humanoides aproveita os clipes de espera, corrida, ataque e impacto e a lista de preferências de cada ritual. O lobo e a minhoca usam a pose de repouso porque o kernel não encontrou uma distribuição humanoide. Em `Creature`, defina `c3d_puppet = false` para optar pela versão rígida.

### Conteúdo das ferramentas de editor

- **World Tools e Vael Landscape** ficam no editor. O perfil lê as posições, máscaras, horário e parâmetros já gravados pelo autor. Não requer a interface dos pincéis na placa.
- **Vael Terrain** usa o nó `res://terrain/terrain.gd` com `c3d_center` em coordenadas originais. Esse centro também vale para Flora e Grass, salvo configuração própria. O exportador consulta `Source.load_field()`, aplica os traços e amostra 17 × 17 pontos em 28 m. A superfície recebe cores por inclinação e serve de piso para a fauna. Não exporta cavernas, camadas de materiais nem colisão volumétrica.
- **Vael Content** usa o objeto de coleta única `pickup.tscn`. Defina `c3d_receiver` como NodePath para um script com `take_potion(amount: int, xp: int, healing: float) -> void`. O sufixo corresponde ao identificador do item. O método opcional `fits_potion` recebe os mesmos argumentos e devolve bool. A coleta esconde a malha apenas se houver capacidade. Requer uma malha e não trata inscrições. Baús, altares, eventos e recursos renováveis precisam de lógica própria.

Para um objeto opaco rígido, `c3d_faces` define o alvo de redução, entre 12 e 2.048 faces. Quando o atlas permite, o exportador reduz a topologia e transfere as cores por face. `c3d_detail` é um Vector3 local que concentra detalhe próximo de um ponto, como o rosto. `c3d_rest_pose` autoriza descartar os pesos do esqueleto para uma figura estática. O original continua disponível no Godot.

## Reproduzir as cenas do VaelGo

Com o VaelGo já importado e as extensões Linux compiladas, execute na raiz do C3D. Os caminhos padrão são `../VaelGo` e `../godot-addons`. As variáveis `VAELGO` e `GODOT_ADDONS` permitem apontar outras cópias.

```sh
.venv/bin/python tests/godot_vael.py
.venv/bin/python tests/godot_vael.py --export
```

O segundo comando requer o SDK e a toolchain da S31. Gera `build/vael/Vila.zip`, `build/vael/Mata.zip` e as prévias em `build/godot`. A cena Mata usa um projeto temporário que referencia os recursos importados do jogo e as versões compartilhadas de Flora, Grass, Fence, Fluid, Fauna e Elements. O teste não instala addons no jogo nem conecta a placa. Para exportar uma cena própria, use as versões com `_c3d_export`, `build_data`, `shallow_step.h`, `export_agent` e `noetic.h`.

O replay alterna toque, teclado e gamepad. Compara cada quadro retido com a pintura completa. Na taverna, quando as malhas rígidas e a câmera param, os dois buffers conservam a imagem e só as áreas do HUD que mudaram voltam a ser pintadas. A imagem `MataExplorar.png` mostra o recorte antes da primeira ação. O teste também alterna as escalas 2×, 4× e 6×. O cenário externo mantém o vento e a água ativos.

### Travessia

A [cena integrada](../tests/vael_addons.gd) combina a Mata com os [mesmos personagens da arena](../tests/vael_actors.gd), a câmera de exploração inclinada e os controles de combate. São 17 objetos, 2.917 triângulos incluindo as duas lebres e seis receitas procedurais de Flora. O recorte usa o controle simplificado do herói e uma bolsa local de teste. O piso do combate ainda é plano.

Em uma PhantomCamera3D que acompanha o personagem, o metadado opcional `c3d_deadzone` indica a margem de deslocamento horizontal em metros por eixo. Com zero, a câmera acompanha cada movimento. Com uma margem positiva, o personagem continua andando livremente e só desloca a câmera ao atingir a borda. O diálogo e os impactos não deslocam a referência de exploração. A câmera recentra após grandes saltos de posição.

Travessia configura essa margem em 1,2 m na lente Orbit. O braço mede 5,05 m. A transição Conversation dura 0,30 s e aponta para 0,68 m acima do chão para enquadrar o rosto sobre o painel. O primeiro nível distante da floresta começa em 5 m. As seis receitas ocupam 840 bytes e geram 12.096 bytes de geometria no carregamento. A cerca usa vãos de 3,5 m. Esses valores ficam no gerador da cena de teste.

```sh
.venv/bin/python tests/godot_crossing.py
.venv/bin/python tests/godot_crossing.py --export
```

O primeiro comando envia as entradas APP1 ao [teste nativo](../tests/vael_crossing.cpp). O segundo compara a pintura retida com a integral em 239 quadros e gera `build/vael/Travessia.zip`. As prévias de conversa e combate são `build/godot/TravessiaConversa.png` e `build/godot/TravessiaCombate.png`. A escala fixa vale só para a prévia no computador.

Na posição inicial, toque fora da barra para recolher a poção. Toque de novo para conversar com o cozinheiro. Use Fechar ou B para sair do diálogo. Arraste para se afastar mais de 1,85 m do cozinheiro e toque para atacar. O botão Pesado também funciona perto do cozinheiro. Soltar um botão da barra preserva a ação escolhida. Durante a conversa o combate pausa e a última linha de respostas recebe os toques na mesma região.

## Tempo e medição

O [código emitido por cena](../platforms/godot/biome.py) usa passos de 1/30 s e recupera até três passos por quadro. O controlador programa os prazos de apresentação com intervalos de 34, 33 e 33 ms. Os ticks intermediários guardam as bordas de entrada. Uma pausa acima de 100 ms reinicia o prazo. Uma sequência de quadros caros pode recuperar até 200 ms guardando um mínimo de 25 ms entre apresentações.

O [teste do relógio](../tests/godot_meter.py) verifica a virada do contador de milissegundos, os eventos curtos, a mudança de resolução e o caminho de vídeo sem extensões. A [cena de teste](../tests/addons_scene.gd) usa os oito pacotes compartilhados em um projeto temporário. O teste da água compara 330 passos com o Godot e o do rio compara outros 90 com as bordas fixas.

```sh
.venv/bin/python tests/godot_meter.py
.venv/bin/python tests/godot_addons.py
.venv/bin/python tests/godot_vael.py
```

### O que a exportação otimiza

Para painéis de 1024 × 600, as escalas 2×, 4× e 6× usam grades de 512 × 300, 256 × 150 e 176 × 100. Na última, o rasterizador corta 16 pixels de cada lado após a ampliação. A câmera e o toque usam o mesmo recorte. O rasterizador monta a linha ampliada na parte livre da memória de trabalho e usa cópia vetorial quando o hart e o alinhamento permitem. Há um autoteste e uma alternativa escalar.

Em cenas 3D com ciclo de luz, diálogo ou fauna, o exportador pode reservar 70.400 bytes para manter a última imagem RGB565 de cada buffer em 6×. A comparação acontece após a correção de cor. Blocos contíguos de oito pixels que mudaram voltam à tela, incluindo as posições antigas de texto e efeitos móveis. A interface usa a união dos blocos realmente escritos e das áreas que a própria interface invalidou. Uma mudança de luz recalcula a cena e preserva a referência de cor. A perda de um buffer ou uma troca de escala força a pintura completa. O caminho não se aplica a canvas misto, oceano ou vegetação com `sway`.

O controlador escolhe a escala inicial segundo o custo esperado. Com reuso em 6× ele começa em 6×, com 2.200 triângulos ou mais começa em 4× e nos demais casos usa 2×. A política respeita `adaptive.max_scale` e `adaptive: false`. Para voltar de 6× com reuso a 4×, exige 90 quadros abaixo da metade de `recover_ms`. A margem evita oscilações após imagens quase iguais. No diálogo, uma troca de seleção invalida apenas a opção anterior e a nova. O texto sob o painel opaco reaproveita os caracteres intactos.

### Medição nativa

`C3D_PROFILE=1` ativa contadores por janela de 90 apresentações. Para uma rodada isolada, o [gerador de bancada](../tests/s31_addons.py) compila o [replay](../tests/addon_meter.cpp) no aplicativo de teste. Use um nome novo por execução. A cópia mede 270 intervalos após 30 quadros de aquecimento. Um toque físico interrompe a execução. As entradas de teste ficam dentro do módulo, com a permissão de leitura do sistema desativada.

```sh
.venv/bin/python tests/godot_addon_pack.py --scene Travessia --bench build/VaelBenchTr01
.venv/bin/python tests/s31_addons.py --report build/medicao.log VaelBenchTr01
```

O primeiro comando apenas prepara a pasta. Use a trava compartilhada na bancada, confirme que a S31 está livre, instale a cópia no SD, rode e salve o log até `[APP1] exit 1`. Remova só a cópia de teste. O segundo comando lê o log. Os FPS representam apresentações solicitadas pelo aplicativo. Os Hz usam os passos fixos de simulação. O Bosque só movimenta a câmera.

### Rodada APP1 na Guition S31

A [planilha de medições](godot-addons-app1-s31.csv) registra o CelerOS 1.24.0, API 71, a 320 MHz. Cada linha identifica o aplicativo distribuído e a cópia instrumentada por hashes SHA-256 distintos. O log confirmou `app heap Duktape=0` e o bloqueio da entrada do sistema sem a permissão `input`. Os comandos de jogo vieram do replay privado do teste. Essa prova não valida um periférico físico.

As onze cenas da série 04 apresentaram 270 quadros cada, depois de 30 de aquecimento. Nenhum triângulo foi descartado. As médias ficaram entre 29,73 e 30,06 FPS. O Bosque não tem simulação contínua. A primeira chamada do controlador levou 27,08 ms para preparar a cena, gerar as árvores a partir de dez receitas e desenhar o quadro. Esse valor exclui a leitura do módulo pelo sistema e a espera do painel.

Na rodada curta, Ritos registrou um intervalo de 115 ms e média de 29,73 FPS. Em Mata, 35 dos 270 intervalos passaram de 34 ms, com pico de 50 ms. A meta de 30 FPS se refere à média. O contador `over34_ms` registra quantos intervalos excederam 34 ms e `peak_ms` informa o maior deles. O relógio fixo pode atravessar o limite de uma janela de medição com um passo a mais ou a menos.

Na série 06, com `--frames 900` tanto na geração quanto na leitura, Rio, Travessia e Ritos completaram 900 apresentações e 900 passos em 30 s cada. O pico foi de 35 ms em Rio e Ritos e de 47 ms em Travessia. A repetição de Ritos foi feita após a OTA na partição `app0`. O pico de 115 ms da primeira rodada não se repetiu.

Para conferir a ocupação da placa, use `celerctl stats --json` e verifique `app1` e `js.active`. Nas imagens anteriores à extensão de telemetria, aguarde o registro de saída do APP1.

## Histórico do controlador anterior com JS

As medições abaixo são anteriores à migração para APP1. Servem de referência de desempenho do perfil antigo.

### Medição original das oito cenas na Guition S31

Medições por USB, CelerOS 1.23.1, API 71, CPU de 320 MHz e apps no SD. Cada linha corresponde a uma execução de aproximadamente oito segundos, com 30 quadros de aquecimento e 240 medidos. As duas rodadas usaram o mesmo roteiro de gestos. A rodada final também mede o tempo de cada etapa do quadro. O [CSV da bancada](godot-addons-s31.csv) contém os intervalos em microssegundos, a contagem de passos, os ciclos do motor e o SHA-256 dos ZIPs originais. Os binários nativos usados na medição são os desses pacotes.

| Cena | FPS inicial | FPS final | Hz finais | p95 final (ms) | Quadros em 2× / 4× / 6× |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bosque | 30,00 | 30,00 | — | 35,00 | 7 / 233 / 0 |
| Bioma | 30,00 | 30,08 | 29,83 | 34,98 | 240 / 0 / 0 |
| Clima | 29,46 | 30,00 | 30,00 | 34,55 | 0 / 6 / 234 |
| Fauna | 26,44 | 30,00 | 30,00 | 34,99 | 0 / 0 / 240 |
| Mata | 23,20 | 30,00 | 30,00 | 35,29 | 0 / 0 / 240 |
| Vila | 26,64 | 30,00 | 30,00 | 41,58 | 0 / 0 / 240 |
| Arena | 30,00 | 30,00 | 29,88 | 34,99 | 240 / 0 / 0 |
| Ritos | 30,03 | 30,00 | 30,00 | 35,00 | 240 / 0 / 0 |

Os 1.920 quadros da rodada final tiveram zero descartes de triângulos por limite. O Bosque só movimenta a câmera. O contador de passos é inteiro e uma diferença de um passo corresponde a cerca de 0,125 Hz nessa janela. Os tempos incluem a espera pelo painel. A média de 30 FPS admite atrasos em quadros individuais, sobretudo nas transições da Vila. O teste cobre recortes de jogo, com a simulação própria de cada cena. Não mede o mundo inteiro do VaelGo, uma sessão prolongada nem a taxa independente do Bullet.

### Travessia e regressão de Mata e Vila

O [CSV da nova rodada](godot-travessia-s31.csv) identifica os ZIPs por SHA-256. A tabela das oito cenas acima corresponde à versão anterior ao pisoteio e ao ajuste dos prazos. Na nova rodada usei o mesmo equipamento, 30 quadros de aquecimento por execução e cópias temporárias no SD.

O roteiro físico de Travessia coleta a poção, abre o diálogo, seleciona uma resposta, fecha o painel e passa a alternar deslocamento e comandos de combate. Depois da abertura, o roteiro de movimento se repete. O teste mede o custo do percurso, inclusive depois da derrota de um personagem. O replay no computador verifica separadamente as transições da conversa, o dano e a participação dos atores no pisoteio.

| Mudança acumulada em Travessia | Quadros | FPS | Hz | p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| Integração inicial | 240 | 27,15 | 29,98 | 43,80 |
| Atualização seletiva da interface | 240 | 27,51 | 30,03 | 44,19 |
| Redução das malhas e nível distante da floresta | 240 | 28,61 | 30,04 | 43,80 |
| Margem e enquadramento de exploração | 240 | 29,61 | 29,98 | 41,45 |
| Transição curta e espaçamento da cerca | 240 | 30,00 | 29,88 | 35,52 |
| Mesma versão em um percurso mais longo | 900 | 30,00 | 30,00 | 34,98 |

A rodada curta com a transição de 0,30 s registrou um intervalo de 141,04 ms. Como o controlador recupera até três passos por quadro, foram 239 passos em 240 quadros. A repetição com 900 quadros teve um máximo de 43,69 ms. A versão final ajusta ainda a altura do alvo da conversa para mostrar o rosto do cozinheiro acima do painel.

| ZIP final | Quadros | Passos | FPS | Hz | p95 (ms) | Maior intervalo (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mata | 240 | 240 | 30,00 | 30,00 | 35,74 | 51,23 |
| Vila | 240 | 240 | 30,00 | 30,00 | 41,52 | 43,43 |
| Travessia, primeira execução | 900 | 901 | 29,89 | 29,92 | 34,98 | 160,05 |
| Travessia, repetição | 900 | 900 | 30,00 | 30,00 | 34,99 | 43,67 |

Nas duas execuções do mesmo ZIP de Travessia, foram 1.800 quadros e 1.801 passos em 60,11 s, ou 29,95 FPS e 29,96 Hz. O pico da primeira execução não se repetiu. A causa desse intervalo permanece em aberto. Os 2.280 quadros medidos dos três ZIPs usaram a escala 6× e não houve descarte de triângulos por limite. O custo com a entrada externa ligada e o desempenho do mundo completo ainda precisam de medição.

No computador, a verificação dos dois buffers em 6× comparou 5.027 quadros com a pintura integral. Foram 330 de Travessia incluindo as prévias, 601 da Mata, 492 da Vila, 360 de Fauna e 3.244 de Clima. A referência da grama sem vento coincidiu nas 19.200 amostras à precisão de 1/2.048 m.
