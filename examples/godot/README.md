# Godot e C3D para CelerOS

Abra [Pátio](patio.tscn) para testar as caixas [GLB](carga.glb) com textura, um marcador com `AnimationPlayer`, um rotor e uma esfera controlada por GDScript. Execute a cena atual com F6 e use as setas para levar a esfera até o marcador amarelo. Fique nele por três segundos para ir ao [Cais](cais.tscn). Cruze a faixa verde e aguarde dois segundos para voltar ao início. Na S31, arraste para andar e solte para parar. Um toque curto encerra o app. [Cubo](cubo.tscn) e [Farol](farol.tscn) usam a câmera orbital com zoom por pinça.

O [exportador](addons/c3d/exporter.gd) lê os nós, o [empacotador](../../platforms/godot/build.py) gera malhas C3M1 ou C3M2 e o SDK do CelerOS compila a C3D e os comportamentos em um módulo nativo CLRN. O [app ES5](../../platforms/godot/main.js) carrega a cena e transmite os controles por toque. O pacote é independente do Godot e do GDNC.

Para montar um cenário por peças, abra [Docas](docas.tscn). A cena usa apenas recursos do Godot e o mesmo [controle da esfera](piloto.gd) do Pátio. Selecione o nó Trapiche para pintar o piso e as cargas na grade. Mova o Facho sob Farol e ajuste a luz ambiente em Entardecer. Compare com a prévia da C3D.

## Converter um projeto existente

Para gerar Linux, Windows, APK de teste e ZIP do CelerOS de uma vez, abra **Projeto → Ferramentas → C3D - Exportar para PC, Android e CelerOS** ou use `.venv/bin/python platforms/godot/export.py caminho/do/jogo --all build/jogo`. Veja o [guia de exportação, compatibilidade 2D e testes na S31](../../docs/godot-projects.md). As instruções de CLRN abaixo se aplicam ao perfil 3D.

O [exportador externo](../../platforms/godot/export.py) recebe a pasta que contém `project.godot`. Ele copia o projeto para uma pasta temporária, ativa o addon e o preset CelerOS S31 nessa cópia, importa os recursos e usa a cena principal. O [Atol](../atol/README.md) é um jogo Godot independente para testar esse fluxo. Substitua `examples/atol` pelo caminho do jogo. Use apenas projetos confiáveis. A cópia protege os arquivos originais das alterações do exportador, mas a importação pode executar código do projeto.

```sh
.venv/bin/python platforms/godot/export.py examples/atol --check
.venv/bin/python platforms/godot/export.py examples/atol --preview
.venv/bin/python platforms/godot/export.py examples/atol --zip build/godot/Atol.zip
```

No perfil 3D sem corpos rígidos, o modo `--check` valida a extração da cena, a tradução de scripts, a montagem do pacote e a sintaxe do C++ de prévia sem exigir o SDK do CelerOS. Com o addon instalado, use **Projeto → Ferramentas → C3D - Verificar compatibilidade** na cena aberta. Confira também os avisos do Godot sobre nós e propriedades ignorados. A aprovação da conversão não garante equivalência de física ou renderização. O modo `--zip` chama o mesmo destino do diálogo de exportação.

### Física com corpos rígidos

Use os nós do Godot e ajuste a frequência em **Projeto → Configurações do Projeto → Física → Comum**. Ao exportar para CelerOS S31, o plugin seleciona Box2D e Bullet conforme a cena. Deixe a opção **S31 · Física 2D nativa** desmarcada para testar a seleção automática. A opção serve para o controlador 2D experimental em cenas sem corpos rígidos. O relatório de exportação em lote mostra os motores, a frequência e o limite de passos por quadro.

Abra [RigidLab](../../tests/fixtures/rigid2d/project.godot), [SpaceLab](../../tests/fixtures/rigid3d/project.godot) ou [DualLab](../../tests/fixtures/mixed_physics/project.godot) como projetos independentes. Consulte o [guia de física](../../docs/godot-physics.md) para exportar esses projetos e conferir os recursos suportados. A verificação de cenas com corpos rígidos também compila os módulos e requer o SDK do CelerOS.

### Mundos contínuos

Use **Visibility Range → End** em cada MeshInstance3D estática para controlar o alcance em metros. Deixe Begin e as margens em zero, sem fade, animação, script ou referência direta por `@onready` nessas peças. A C3D calcula a distância da câmera ao centro da caixa da malha e reaproveita as vagas livres após mover o personagem. Colisões e sensores permanecem ativos. Malhas idênticas com a mesma base e materiais compartilham geometria, mesmo em posições diferentes.

Para limitar o custo de qualquer posição da câmera, o conversor projeta as esferas de alcance em discos no chão e mede a sobreposição máxima por varredura angular. Soma os objetos permanentes e as instâncias reservadas. Esse teto pode rejeitar combinações que nunca aparecem juntas. O relatório mostra a geometria do mundo, o máximo simultâneo estimado e os dois lotes. O descarte pelo campo de visão e pelas faces voltadas para trás ocorre depois.

## Experimentar no Linux

Use Godot 4.7+ (testado no 4.8), Python 3.10+, Node.js 18+ e um compilador C++17. Para exportar textos, instale DejaVu Sans Bold (`fonts-dejavu-core` no Debian e Ubuntu). Execute a partir da raiz da C3D. O addon procura primeiro `.venv/bin/python` e depois `python3`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pyserial
godot --editor --path examples/godot res://patio.tscn
```

1. Mude `velocidade` no Inspector de `Piloto` ou `voltas` no de `Rotor`. Salve os scripts e as outras cenas antes de exportar.
2. Em **Projeto → Ferramentas → C3D - Prévia no PC**, confira o primeiro quadro da C3D. A prévia usa a cena aberta, inclusive alterações ainda sem salvar. O PNG fica em `build/godot/Patio.png`. O botão de executar do Godot continua usando o renderizador do próprio Godot.
3. Para compilar, instale o compilador RISC-V do ESP-IDF e mantenha um checkout do CelerOS ao lado da C3D. Para outro caminho, defina `CELEROS_ROOT` antes de abrir o editor. Use **Projeto → Ferramentas → C3D - Compilar para CelerOS**. Confira o resultado do lint e a pasta gerada no painel de saída.
4. Para instalar, use **C3D - Compilar, instalar e executar**. Informe a porta USB ou o IP já pareado no celerctl. A variável opcional `CELER_PORT` preenche o campo. A ação compila, verifica placa, API e cartão, sincroniza a pasta completa e solicita a abertura do app.

Em **Projeto → Exportar**, os presets **Guition S31**, **Pátio S31** e **Docas S31** usam
a plataforma **CelerOS S31**. Escolha a cena em **C3D / Scene** ou deixe
o campo vazio para usar a cena principal. Clique em **Exportar Projeto**
para obter o ZIP completo de microSD. A opção **Compress Zip** muda a
compressão sem alterar os arquivos instalados. Para repetir no terminal
a partir da raiz da C3D, após importar o projeto, use

~~~sh
godot --headless --path examples/godot --export-release "Guition S31" /tmp/Farol.zip
godot --headless --path examples/godot --export-release "Pátio S31" /tmp/Patio.zip
godot --headless --path examples/godot --export-release "Docas S31" /tmp/Docas.zip
~~~

O terminal usa a cena salva. Execute a importação antes de usar GLB e WAV em um checkout novo. A opção `--ms` avança animações e scripts para a prévia. Sem o caminho da cena, o addon usa a cena principal do projeto.

```sh
godot --headless --path examples/godot --import
godot --headless --path examples/godot -s addons/c3d/cli.gd -- res://patio.tscn --preview --ms 1000
godot --headless --path examples/godot -s addons/c3d/cli.gd -- res://patio.tscn
```

Use uma Guition S31 de bancada com o [perfil experimental CLRN](https://github.com/Celer-Brasil/CelerOS/blob/main/boards/guition-s31/README.md#experimental-clrn-loader-from-microsd-or-littlefs) e cartão microSD. O carregador executa código nativo privilegiado e vem desativado no firmware padrão. Use somente projetos e pacotes confiáveis. Instale a pasta inteira, pois a sincronização remove arquivos ausentes na origem.

```sh
.venv/bin/python ../CelerOS/tools/celerctl.py devices -l
godot --headless --path examples/godot -s addons/c3d/cli.gd -- res://patio.tscn --deploy PORTA
```

Substitua `PORTA` pela porta da S31. O comando `--deploy` substitui `/sd/apps/Patio` e encerra o aplicativo atual. O comando `info` não identifica o perfil CLRN. Verifique esse perfil no firmware antes de instalar.

## Programar os objetos

O [compilador da C3D](../../platforms/godot/gdscript.py) traduz um subconjunto de GDScript para C++ durante a exportação. O [GDNC](https://github.com/anomaleigh/gdnc) gera bibliotecas para os templates de exportação do Godot. A C3D tem seu próprio destino RISC-V e usa um passo nativo por quadro, limitado a 200 ms. O código gerado atualiza diretamente os objetos do renderizador. Nenhum arquivo `.gd` segue para a placa.

### Personagens, câmera e troca de cenas

O Pátio tem dois `CharacterBody3D`. O [piloto](piloto.gd) lê os eixos do toque. A [patrulha](patrulha.gd) inverte o sentido nos limites definidos no Inspector. Os dois usam `move_and_slide()`. A máscara de cada corpo determina com quais camadas ele colide. A C3D separa os círculos no plano horizontal, sem transferir impulso. Todos os personagens precisam enxergar o mesmo conjunto de caixas estáticas.

No Pátio a câmera está na raiz. No Cais, `Piloto/Camera` é filha direta do personagem e acompanha sua posição com distância e inclinação fixas. Para testar o acompanhamento no seu projeto, arraste a `Camera3D` para o personagem na árvore e ajuste a posição local. Deixe apenas uma câmera atual.

O temporizador `Destino/Avancar` chama o método abaixo. Sair do sensor interrompe a contagem. O [portal do Cais](portal.gd) usa o mesmo comando para voltar.

```gdscript
func proxima_fase() -> void:
    get_tree().change_scene_to_file("res://cais.tscn")
```

Use uma chamada por linha com caminho literal canônico `res://` entre aspas duplas. O exportador segue as referências a até oito arquivos `.tscn`, incluindo a cena inicial. Cada arquivo entra uma vez, mesmo em ciclos. A troca acontece no próximo passo e reinicia objetos, scripts, sensores e temporizadores da cena de destino. As malhas permanecem na memória, em um pacote de menos de 1 MiB. Acima de 128 KiB, o exportador divide os dados em `models.bin`, `models1.bin` e assim por diante. O carregador confere o tamanho das partes e reúne os dados diretamente na PSRAM.

### Estado compartilhado e rotas

- Em Projeto → Configurações → Globals → Autoload, registre um singleton `.gd` de dados que estenda `Node`. A C3D inicializa seus campos ao abrir o app e os conserva entre as cenas, inclusive no retorno à inicial. Use campos dos tipos aceitos pelo compilador e métodos comuns, sem callbacks ou acesso à árvore no singleton. Não há gravação em disco. Veja [Expedição](../atol/expedicao.gd).
- Os scripts leem e atribuem campos tipados de outras instâncias por referências `@onready`. Para reposicionar um personagem, atribua `position` como Vector3. Para uma malha com base identidade use `rotation.y` em radianos.
- Declare `var grafo := AStar3D.new()` e `var rota := PackedVector3Array()`. Há suporte a `add_point`, `connect_points` com conexão bidirecional opcional, `has_point`, `get_closest_point` e `get_point_path`. Cada grafo usa IDs de 0 a 31, distância euclidiana e peso unitário. Use `size()`, `is_empty()` e índices para ler a rota. Um destino desconectado devolve uma rota vazia. O desempate em caminhos equivalentes e a resposta das colisões podem diferir do Godot. Veja as [sentinelas](../atol/mina.gd).

### HUD e efeitos sonoros

Monte o HUD com `Control`, `ColorRect` e `Label`. A C3D resolve âncoras e margens para 1024 × 600 e desenha os controles sobre o 3D na resolução do painel. Use cores opacas e controles sem rotação, escala ou recorte. Cada texto ocupa uma linha de até 128 caracteres Latin-1, com tamanho de 8 a 80 px. O empacotador rasteriza os textos em DejaVu Sans Bold. Confira a largura na prévia.

```gdscript
@onready var aviso: Label = $"../HUD/Objetivo"
@onready var som: AudioStreamPlayer = $Som

func anunciar() -> void:
    aviso.visible = true
    aviso.text = "Entrega concluída!"
    som.play()
```

A C3D reutiliza os dois buffers do painel. Um `ColorRect` opaco e sempre visível protege do redesenho os blocos inteiros de 16 × 8 pixels que cobre em 2×. Alinhar o fundo dos painéis a essa grade reduz as escritas em PSRAM. Os marcadores podem se mover livremente entre os blocos. A camada de cenário para câmera fixa conserva também a profundidade, para que os personagens passem por trás dos objetos.

Para marcadores de mapa, leia ou atribua `position` como `Vector2` em um `ColorRect` sem filhos. A posição é relativa ao controle pai e a área desenhada é limitada à tela. Veja o [radar do Atol](../atol/atol.gd). Atribua textos literais ou `str(contador)` com um inteiro a `Label.text`. Reserve espaço para todos os algarismos. Use `visible` para exibir ou ocultar um controle e seus filhos. Para áudio, selecione o WAV na aba Importar, desative a compressão e reimporte. Use PCM de 16 bits mono ou estéreo, 8 a 48 kHz, até 250 ms, sem repetição, com pitch 1 e barramento Master. O exportador aplica o volume e converte a taxa para a próxima frequência compatível com o ES8389 da S31 (8, 16, 44,1 ou 48 kHz). Efeitos idênticos compartilham um arquivo.

Na placa, `System.playWav` bloqueia o jogo durante a reprodução. O [efeito de chegada](pulso.wav) dura 70 ms. Por quadro vale o último pedido de reprodução, por `autoplay` ou `play()`. A prévia registra o pedido no terminal sem tocar o som.

### Sinais, áreas e temporizadores

O [piloto](piloto.gd) usa um `Vector2` para andar. Quando a esfera entra no sensor do [destino](destino.gd), o jogo mostra um visto verde, cria um [anel](onda.tscn) e acelera o [rotor](giro.gd). Após 1,5 s, o anel desaparece e o rotor volta à velocidade inicial. Saia do alvo e volte para repetir.

Para experimentar, abra [Pátio](patio.tscn). Selecione o nó de origem e abra o painel **Sinais**. Estas conexões estão salvas na cena.

| Origem | Sinal | Método chamado |
| --- | --- | --- |
| Destino/Sensor | `body_entered` | `Destino.entrar` |
| Destino/Sensor | `body_exited` | `Destino.sair` |
| Destino | `chegada(fator: float)` | `Rotor.acelerar` |
| Destino/Tempo | `timeout` | `Destino.terminar` e `Rotor.normalizar` |
| Destino/Avancar | `timeout` | `Destino.proxima_fase` |

O exportador aceita conexões diretas persistentes. Use `signal` e `.emit()` em scripts de malhas ou do personagem. O destino precisa ter um método sem retorno com os mesmos tipos de argumentos. Conexões feitas em tempo de execução, `bind`, sinais diferidos e conexões de disparo único ficam fora deste perfil.

- **Area3D** deve permanecer fixa com `monitoring` ativo. Use uma `CollisionShape3D` com esfera ou caixa alinhada aos eixos, sem escala. A máscara da área seleciona a camada do personagem. O argumento de entrada e saída é do tipo `Node3D`. A entrada e a saída são detectadas separadamente por personagem. A C3D testa sobreposição uma vez por passo, então um movimento rápido pode atravessar um sensor estreito.
- **Timer** aceita `wait_time`, `autostart`, `one_shot`, `start()`, `start(segundos)`, `stop()`, `is_stopped()` e leitura de `time_left`. Mude `Destino/Tempo → Wait Time` no Inspector para ajustar a duração. O relógio avança com o quadro e dispara no máximo uma vez por passo.
- **Instâncias** usam `@export var efeito: PackedScene`. Atribua no Inspector uma cena com uma única `MeshInstance3D` visível, sem script nem filhos. Declare uma referência de campo por instância simultânea. Cada referência reserva uma das 24 vagas da cena e usa um único modelo. A C3D reutiliza essa vaga sem alocar memória durante o jogo. Use pai sem escala ou rotação. A instância acompanha a translação do pai e aceita posição local em `Vector3`.

Trecho de [destino.gd](destino.gd) que cria o efeito e permite novas entradas antes do fim do temporizador.

```gdscript
func entrar(_corpo: Node3D) -> void:
    mostrar_resultado(true)
    if not is_instance_valid(onda):
        onda = efeito.instantiate()
        add_child(onda)
    onda.position = Vector3.UP * 0.15
    chegada.emit(6.0)
    tempo.start()
```

Em `terminar()`, `onda.queue_free()` libera a vaga para reutilização. A C3D marca a referência como inválida imediatamente. Use `is_instance_valid()` antes de acessar a onda em outros callbacks.

### Subconjunto aceito

- Além de `MeshInstance3D` e `CharacterBody3D`, scripts em `Node`, `Node3D` e `Area3D` podem coordenar a cena e receber sinais sem gastar uma vaga de desenho. Esses controladores não movem a hierarquia. Leia `global_position` de personagens e malhas por referências `@onready`. Use `show()` e `hide()` em controles ou malhas referenciados.
- O compilador aceita `@export_range` na linha da variável, expressões condicionais, `sin`, `cos`, `atan2`, `absf`, `minf`, `maxf`, `clampf` e `lerpf`. Para vetores também aceita igualdade, escrita de componentes, `distance_to`, `distance_squared_to`, `dot`, `direction_to`, `lerp` e `move_toward`.
- Use `for i in 4` ou `for i in range(6, 0, -1)` com inteiros literais, até 1.024 iterações por laço, sem aninhamento. Há suporte a `break`, `continue` e `pass`.

- Use uma instrução por linha. Declare `var`, `const` e `@export var` com `bool`, `int`, `float`, `Vector2` ou `Vector3`. O compilador também infere tipos pelo valor inicial. Inicialize campos com literais ou expressões constantes. Cada instância tem seu próprio estado na memória da cena. Reiniciar restaura os valores do Inspector.
- Use `if`, `elif`, `else`, comparações, `and`, `or`, `not`, parênteses, `PI`, `TAU`, `+`, `-` e `*`. Na placa os inteiros têm 64 bits e os reais têm 32 bits. Literais numéricos e valores do Inspector têm módulo máximo de um milhão.
- Vetores aceitam soma e subtração entre dimensões iguais, multiplicação por escalar, leitura de componentes, `length()`, `length_squared()` e `normalized()`. Use `ZERO`, `ONE`, `UP`, `DOWN`, `LEFT` e `RIGHT`. Em 3D também há `FORWARD` e `BACK`.
- Funções recebem escalares e vetores. Parâmetros sem tipo usam `float`. Declare o tipo de retorno para usar uma função em expressões e retorne um valor em todos os caminhos. Funções que alteram o estado da cena usam `void` ou omitem o tipo de retorno.
- Resolva referências com `@onready var alvo = $"../Destino"` ou `get_node("../Destino")`. O caminho relativo deve apontar para uma malha exportada, um personagem, um Timer, um controle ou um AudioStreamPlayer. O compilador confere o destino, o método, os argumentos e os ciclos de chamadas na exportação. Para mostrar ou ocultar uma malha use `alvo.visible`. Deixe-a visível no editor para que entre no pacote e esconda-a em `_ready()` se necessário.
- A C3D inicializa os campos e chama `_ready()` no primeiro passo. A cada quadro verifica as áreas, avança os temporizadores, executa os `_physics_process(delta)` e depois os `_process(delta)`, na ordem de exportação dentro de cada fase. A física avança com o tempo do quadro. O Godot pode executar mais de um passo físico por quadro.
- Leia `position.x`, `.y` ou `.z` do próprio nó. Em `MeshInstance3D`, use `+=` e `-=` para deslocar ou `rotate_y(radianos)` para girar. Use pai sem escala nem rotação e separe a malha programada da animada.
- O personagem conserva `velocity` entre quadros. Atribua um Vector3 ou altere os eixos X e Z. Chame `move_and_slide()` uma vez em `_physics_process`, fora de condicionais e laços. A simulação usa apenas a velocidade horizontal e separa os corpos sem recalcular a velocidade de contato do Godot. Para orientar a malha filha direta com base identidade, use uma referência `@onready` e atribua `rotation.y` em radianos.
- O arraste representa um direcional analógico. `Input.get_vector`, `Input.get_axis`, `Input.is_action_pressed` e `Input.get_action_strength` aceitam os nomes padrão `ui_left`, `ui_right`, `ui_up`, `ui_down` ou ações do Input Map associadas a WASD ou setas. O toque usa zona morta própria. Para uma ação de contexto use `Input.is_action_just_pressed("interagir")` com a tecla E, espaço ou Enter no Input Map, ou use `ui_accept`. Todas representam o mesmo toque curto ao soltar. Nessas cenas, dois dedos encerram o app. Sem a ação, o toque curto continua encerrando. Gravidade, laços dinâmicos, recursão, coleções gerais e árvores arbitrárias de instâncias ficam de fora.

### Reproduzir um percurso

Defina `C3D_TOUCH_TRACE` com o caminho absoluto de um JSON como `[[200,300],[300,300],[300,300]]`. O primeiro ponto fixa a origem e cada ponto seguinte dura 20 ms. A prévia aplica a sequência antes do tempo adicional indicado por `--ms`. Com `C3D_TRACE_STATE=1`, cada linha `C3D_SLOT` informa índice, X e Z globais nos eixos do Godot, giro aplicado em radianos, visibilidade e altura Y global. `C3D_SCENE` indica o índice da cena e a posição da câmera. `C3D_AUDIO` identifica a cena e o efeito solicitado.

Com `C3D_BENCH=1`, a prévia redesenha a tela inteira a cada passo. Com `C3D_BENCH=retained`, alterna dois buffers e reaproveita os blocos intactos como na S31. Para comparar cada quadro retido a um redesenho completo, acrescente `C3D_VERIFY_RETAINED=all`. A verificação força o modo retido e termina no primeiro pixel divergente.

A linha `C3D_BENCH` informa picos de triângulos selecionados e rasterizados, descartes acumulados e tempo médio no PC. A partir de dois quadros, `C3D_PROFILE` mostra P50, P95 e P99 em milissegundos para o passo de jogo e a renderização juntos. As médias de pose, geometria e pintura medem só o núcleo de renderização. Os tempos excluem o primeiro quadro e a comparação de referência. Para medir desempenho, rode sem verificação e repita a mesma trilha. A prévia não mede o tempo de apresentação no painel.

```sh
mkdir -p build
.venv/bin/python -c 'import json,sys; sys.path.insert(0,"tests"); from atol_cases import foundry; print(json.dumps(foundry()))' > build/expedicao.json
C3D_TOUCH_TRACE="$PWD/build/expedicao.json" C3D_BENCH=retained \
  .venv/bin/python platforms/godot/export.py examples/atol --preview
```

Execute `.venv/bin/python tests/godot.py -v` na raiz com Godot instalado para comparar o percurso no Godot a 50 Hz e na prévia da C3D. O teste compara posições dos dois personagens, visibilidade, altura do anel, rotação, câmera e retorno ao Pátio. Também confere as mudanças no HUD e os disparos de áudio.

## Construir por peças

- Em um `GridMap`, escolha uma `MeshLibrary`. O exportador incorpora os centros das células, orientações, escala e transformações dos itens. Para bloquear a passagem, inclua uma `BoxShape3D` no item. A caixa deve permanecer alinhada aos eixos no mundo. Giros de 90° servem. A altura e as camadas de colisão filtram as caixas que atingem o personagem. Acima de 96 obstáculos, o exportador tenta unir faixas contíguas de mesma largura sem fechar passagens.
- Em um `MultiMeshInstance3D`, use transformações 3D salvas e ajuste `visible_instance_count`. Marque `use_colors` e, no material, `vertex_color_use_as_albedo` para multiplicar o albedo pela cor de cada instância. A cor por vértice também participa da multiplicação. Evite dados personalizados de shader. Cada cópia ocupa espaço no pacote e consome triângulos.
- Mantenha a grade e o conjunto de instâncias sob nós fixos. A exportação agrupa superfícies próximas preservando seus materiais e UVs. Personagens, malhas com script, animações e alvos de `@onready` mantêm vagas individuais. Também há agrupamento automático em cenas com mais de 20 malhas comuns.
- Em `SpotLight3D`, a C3D usa posição, direção, cor, energia e abertura de 1° a 90°. A atenuação angular controla a largura da borda do cone. A queda com a distância segue a C3D. Alcance exato, sombras e projeção de texturas ficam de fora.
- Em `WorldEnvironment`, selecione **Color** em **Background** e **Color** ou **Disabled** em **Ambient Light**. A C3D multiplica as cores pelas energias e limita os canais ao intervalo de 0 a 1. Céu procedural e pós-processamento ficam de fora.

## Animar o cenário

Abra [Gaivota](gaivota.tscn) e reproduza o clipe `voo` no `AnimationPlayer`. Selecione um osso de uma asa, altere uma chave de rotação e confira o resultado na prévia. A malha usa cores por vértice. Na cena [Docas](docas.tscn), ajuste o brilho da lanterna no material e a velocidade dos respingos nos dois emissores.

- Deixe a malha diretamente sob o `Skeleton3D`, com transformação local identidade. Use uma única raiz e até 24 ossos ativos, com os pais antes dos filhos. A escala do esqueleto deve ser uniforme e positiva. A `Skin` pode referenciar ossos por nome ou índice. Sem esse recurso, o exportador usa o repouso. Dos quatro ou oito pesos de cada vértice, a C3D conserva o maior e avisa quando há mistura.
- Anime rotações dos ossos e a posição da raiz no clipe em autoplay. Há um clipe por player. Mantenha o repouso dos ossos sem escala e controle o deslocamento do personagem por script. Para conferir os pivôs em metros nos eixos do Godot, execute a prévia com `C3D_TRACE_JOINTS=1`.
- Para respingos, use `CPUParticles3D` ou `GPUParticles3D` com `ParticleProcessMaterial`, um passe e uma malha opaca. Use um emissor fixo em ponto ou caixa. Velocidade inicial, abertura, gravidade, escala, tempo de vida, pré-aquecimento e emissão única ou cíclica definem a trajetória. Marque `use_fixed_seed` para preservá-la ao renomear o nó. O exportador sorteia os parâmetros e a C3D calcula a posição em código nativo. Curvas, colisões, trilhas e shaders de partículas ficam de fora.
- Para colorir os vértices, marque `vertex_color_use_as_albedo`. A emissão constante soma cor ao albedo, limita a intensidade e exibe a superfície sem sombreamento. Adicione uma luz para iluminar objetos próximos.

### Mover uma malha com Path3D

Desenhe uma `Curve3D` em um `Path3D`. Acrescente um `PathFollow3D` com **Rotation Mode → None**, sem deslocamentos e com **Top Level** desligado. Coloque sob o guia a malha rígida ou o grupo visual que deve percorrer a curva.

No clipe em **Autoplay** do `AnimationPlayer`, anime `progress_ratio` de 0 a 1 ou `progress` em metros. Crie uma única trilha contínua com interpolação linear e chaves no início e no fim. Para ir e voltar, use **Ping-Pong**. Para repetir no mesmo sentido, faça coincidir as posições inicial e final. A exportação amostra a hierarquia a 30 Hz e conserva a orientação da malha. Câmeras, colisões, partículas e luzes móveis ficam fora desse perfil.

### Projeção reutilizável para vegetação e ondas

No [Atol](../atol/README.md), as folhas são malhas nativas com um script de [vento](../atol/brisa.gd). O metadado booleano `c3d_sway` ativa uma otimização opcional. Use uma câmera de orientação fixa com eixo horizontal paralelo a X e um personagem. Cada malha marcada precisa estar visível, com script, material sem iluminação, cor uniforme por face, sem textura ou esqueleto e até 2.500 triângulos. Mantenha o pivô à frente da câmera. Preserve a visibilidade e a rotação.

- Em câmera fixa, mova as malhas apenas em X. A C3D guarda as arestas e os gradientes de profundidade das faces. Coloque o detalhe dispensável no final da árvore.
- Na câmera que acompanha o personagem, use superfícies planas horizontais na mesma altura e acompanhe a translação do personagem. A variação relativa só pode ocorrer em X. O rasterizador guarda os intervalos que cada triângulo cobre nas linhas da tela e divide o orçamento entre as instâncias. O deslocamento do conjunto é aproximado pela profundidade do pivô e limitado a quatro pixels internos em cada sentido.

A cada quadro, o rasterizador aplica os deslocamentos, desenha as faces selecionadas e calcula a oclusão com os atores. A densidade se ajusta ao saldo até 5.000 triângulos após o recorte dos objetos comuns. No Godot nativo a densidade é integral. A opção acrescenta uma reserva de 384 KiB na placa. Em cenas de câmera fixa com pelo menos 10.000 faces de vegetação, o exportador reserva mais 256 KiB para elevar o teto de detalhes e atores a 10.000.

### Oceano com malha projetada

O metadado booleano `c3d_ocean` em um único `MeshInstance3D` de `PlaneMesh` seleciona a implementação nativa de [ondas do Atol](../atol/ondas.gdshader). Use o plano horizontal em Y igual a zero, sem escala, rotação ou script. A câmera de seguimento precisa estar pelo menos dois metros acima da água e apontar para baixo, sem horizonte. Use `c3d_sway` em outra cena.

O metadado solicita a superfície contínua da C3D com três ondas predefinidas. A implementação ignora as dimensões e o shader do plano original. O exportador não traduz shaders arbitrários. Os objetos comuns continuam com limite de 5.000 triângulos. A água é gerada por faixa com um orçamento combinado de 10.000 após o recorte. A densidade depende também da resolução interna.

Para modular as ondas pelo jogo, use o metadado opcional `c3d_storm` no plano do oceano. O valor é o nome de um campo `float` de Autoload, por exemplo `Expedicao.temporal`. A C3D lê a intensidade a cada passo, limita o valor entre 0 e 1 e multiplica a amplitude da água e dos apoios por `1 + 0.83 * intensidade`. A paleta da água muda em 0,5. O [shader do exemplo](../atol/ondas.gdshader) mistura as cores de forma contínua no Godot.

O metadado numérico `c3d_deadzone` em uma `Camera3D` filha de `CharacterBody3D` define a margem de seguimento em metros nos eixos horizontais. O padrão é zero. A câmera acompanha a parte do movimento que excede essa margem e recentraliza em saltos maiores que 3 m. Acima de 1,25 m/s em um eixo, a câmera recupera 1 m/s da defasagem nesse eixo. O Atol usa 0,45 m e reproduz esse comportamento no Godot no componente de flutuação.

### Materiais spatial

O conversor [spatial.gd](addons/c3d/spatial.gd) reconhece materiais opacos com `shader_type spatial`, `render_mode unshaded` e, opcionalmente, `cull_disabled`. Use um único `fragment()` com uma atribuição de `ALBEDO`. O [shader dos cristais](../atol/cristal.gdshader) usa esta forma.

```glsl
shader_type spatial;
render_mode unshaded;
uniform vec4 mel : source_color;
uniform vec4 sol : source_color;
uniform float brilho;

void fragment() {
    ALBEDO = COLOR.rgb * mix(mel.rgb, sol.rgb, brilho);
}
```

Salve os parâmetros no `ShaderMaterial` pelo Inspector. A expressão aceita `vec3` numérico, `.rgb` de uma cor ou `mix` de duas cores com peso constante ou uniforme. O fator inicial `COLOR.rgb *` é opcional. O exportador calcula a cor na conversão. Mudanças dos parâmetros em execução, `TIME`, texturas, iluminação personalizada, transparência e deslocamento de vértices ficam fora desse subconjunto. O conversor rejeita outros corpos de shader. As ondas e o clima têm adaptadores próprios.

### Atmosfera e chuva

O [Atol](../atol/atmosfera.tscn) usa um `CanvasLayer` com shader de tela, `CPUParticles2D` e desenho de faíscas. No perfil 3D de 512 × 300 ampliado 2×, a C3D substitui a camada inteira por um efeito nativo antes de desenhar a interface. A iluminação varia em espaço de tela e as sombras usam a projeção dos objetos no plano receptor. O adaptador é específico para este efeito. Ele não traduz shaders arbitrários, scripts da camada ou sistemas de partículas genéricos.

Configure uma camada por cena. No mar, os metadados da instância são os seguintes.

```ini
metadata/c3d_atmosphere = {"clock": "Expedicao.hora", "rain": "Expedicao.temporal", "strike": "Expedicao.idade_raio", "target": "Expedicao.alvo_raio", "warning": "Expedicao.aviso_raio"}
metadata/c3d_lamp = NodePath("../Barco")
metadata/c3d_casters = ["../Barco/Lancha", "../CorsarioLeste/Vela", "../CorsarioOeste/Vela", "../CorsarioNorte/Vela"]
```

Os três primeiros nomes apontam para campos `float` de Autoload. O jogo controla o relógio em segundos de 0 a 40, a intensidade de 0 a 1 e a idade do último raio em segundos. Inicialize a idade acima de 0,65 e zere no impacto. O caminho relativo à camada aponta para o `CharacterBody3D` que carrega a luz.

Para controlar o ponto de impacto, forneça em conjunto `target` (posição global em `Vector3`) e `warning` (segundos restantes em `float`). A C3D projeta o círculo de 2 m e o raio a partir desses campos. A lógica de dano pertence ao jogo.

A lista opcional `c3d_casters` aceita até seis caminhos relativos a malhas móveis. A C3D extrai o contorno em duas faixas de altura e projeta a sombra ao longo do ciclo solar. Em terra, ajuste `c3d_ground` à altura do piso em metros. Para barcos com `c3d_buoyancy`, a C3D também espelha o contorno e a cor média de cada faixa na linha de flutuação. O relevo das ilhas e a vegetação não participam desse reflexo. O [shader de projeção no Godot](../atol/projecao.gdshader) usa os vértices da própria malha, por isso os contornos diferem entre os renderizadores.

Use um emissor retangular contínuo com extensão horizontal mínima de 512 px. São aceitas de 1 a 150 gotas opacas (48 no Atol), gravidade e dispersão zeradas, uma velocidade fixa para baixo com componente lateral de até 100% da vertical e vida de 0,25 a 4 s. O deslocamento vertical por vida deve ficar entre 540 e 660 px. A C3D usa a quantidade, a cor, a inclinação e a velocidade das gotas. As trajetórias individuais podem diferir entre a prévia e o Godot.

### Flutuação de cascos e acessórios

Em uma cena com `c3d_ocean`, adicione `c3d_buoyancy` do tipo `Vector2` à malha centralizada de um `CharacterBody3D`. Use como filho direto, sem rotação local, escala ou esqueleto. Os valores são as distâncias do centro aos apoios longitudinais e laterais, de 0,1 a 128 m. A lancha usa `Vector2(0.68, 0.39)`. A C3D substitui o script dessa malha pela flutuação nativa. Mantenha a lógica de jogo no corpo. O [componente do Atol](../atol/flutuacao.gd) reproduz o movimento no Godot e atualiza o parâmetro `tempo` do shader na lancha.

O [motor](../atol/turbo.gd) demonstra o suporte a `global_transform = lancha.global_transform` em `_ready` e `_process`. Use uma referência direta `@onready` à malha flutuante e um acessório rígido sem transformação de base. A C3D mantém o acessório vinculado ao casco e compartilha sua pose em cada quadro.

### Preparação da cena fixa

Se uma única cena secundária utilizar tanto o terreno em cache como vegetação densa de câmera fixa, a C3D prepara esses dados na abertura. A preparação usa a memória já reservada e não executa os scripts da cena. Mudanças de resolução invalidam a projeção. Quando várias cenas disputam essa memória, o preparo continua sob demanda.

Se os modelos juntos excederem 256 KiB, o exportador tenta comprimi-los em um bloco LZ4 antes de dividir os arquivos. Instale `liblz4` ou o módulo Python `lz4` no computador. A placa reserva espaço para as duas representações e descompacta uma vez ao abrir. A compressão não garante que o pacote caiba na cota de recursos do CelerOS.

## Custo na Guition S31

Em Docas, 172 peças fixas ocupam sete vagas. A esfera e a gaivota usam uma cada. Os 45 respingos usam três, com até 23 partículas por lote. A cena totaliza 12 vagas, 3.033 triângulos e 102.192 bytes em `models.bin`.

Quando há personagem, câmera fixa e grupos estáticos ou pelo menos 512 triângulos fixos sem referências de script, o exportador reserva 600 KiB adicionais de PSRAM no app. Na primeira pintura a C3D guarda a cor e a profundidade dos grupos em 512 × 300. Depois, restaura apenas os blocos afetados pelos objetos móveis quando a tela é retida. A saída é 1024 × 600. Para vértices fixos fora desse fundo, a C3D pode guardar a iluminação por 12 bytes por vértice. Cenas com câmera orbital ou que segue o personagem continuam reprojetando o cenário.

| Docas na S31 a 320 MHz | FPS médio | Tempo de quadro p95 | Máximo | Renderização mediana |
| --- | ---: | ---: | ---: | ---: |
| Sem guardar o fundo | 15,57 | 66 ms | 67 ms | 41,55 ms |
| Com cor e profundidade em memória | 46,40 | 22 ms | 24 ms | 4,25 ms |

Cada execução mediu 360 quadros após 30 de aquecimento, com o piloto parado, a gaivota e os respingos em movimento. O teste temporário com API 69 não leu toques. Nenhum triângulo foi descartado por limite. As taxas valem para essa cena e carga.

Na prévia do PC, use `C3D_NO_STATIC_LAYER=1` para redesenhar o fundo ou `C3D_NO_LIGHT_CACHE=1` para recalcular as cores. O teste de Docas usa `C3D_VERIFY_LAYER=1` para comparar 100 quadros com e sem a otimização. Empates de profundidade podem mudar a cor de alguns pixels.

## Criar outra cena

Copie [addons/c3d](addons/c3d) para `res://addons/c3d` no seu projeto, ative C3D nas configurações de plugins e indique a pasta do repositório em **Ferramentas** na [janela de exportação](../../docs/godot-projects.md). Também é possível definir `C3D_ROOT` antes de iniciar o editor. Para recursos importados, faça a importação do Godot antes de usar a linha de comando.

Use [cubo.tscn](cubo.tscn) como ponto de partida. A cena tem uma caixa, uma luz pontual e uma câmera em (0, 0, 3). O nome da raiz define a pasta em `build/godot/` e o identificador `local.c3d.cubo`. Nomes com até 24 letras ASCII ou dígitos, começando por letra, são preservados. Nos demais, o addon gera um identificador ASCII com sufixo derivado do nome. Uma nova compilação substitui os arquivos gerados de mesmo nome.

| Recurso | O que chega à placa |
| --- | --- |
| Geometria | De 1 a 24 vagas após o agrupamento, incluindo as instâncias dinâmicas reservadas. Arraste um GLB importado para a cena e posicione a instância. Use Skeleton3D e Skin para articulações. Blend shapes ficam de fora. O exportador incorpora escala e rotação da hierarquia e recalcula as normais. |
| Materiais | Albedo opaco, cores por vértice, emissão constante, faces duplas, modo sem sombreamento e UV1 com escala, deslocamento e repetição. Até 31 texturas RGB565 com lado máximo de 128 px, até quatro mipmaps extras e 512 triângulos texturizados por lote. A prévia informa quantos usaram apenas cor por excesso de triângulos. |
| Animação | Clipe em autoplay por `AnimationPlayer`, até 60 s, com posição e rotação de malhas ou grupos visuais. Amostragem a 30 Hz, reprodução única, repetição ou ida e volta. Até 24 ossos por esqueleto. Escala animada e trilhas de métodos ficam de fora. |
| Partículas | Até 256 por emissor, sujeitas aos limites de vagas, triângulos, vértices e tamanho do pacote. |
| Movimento | Cada `CharacterBody3D` usa uma malha e uma esfera ou cápsula centradas, sem escala, com raio de 0,05 a 2 m. A C3D simula um círculo no chão em ±128 m. Até 96 caixas de `StaticBody3D` ou `GridMap` alinhadas aos eixos, filtradas por altura e máscara. Sem gravidade, salto ou dinâmica de corpos rígidos. |
| Câmera | Perspectiva sem rotação no eixo de visão ou deslocamentos, inclinação até 85°. Marque a atual se houver várias. A C3D usa corte próximo de 0,4 m e renderiza a 512 × 300 para o painel de 1024 × 600. |
| Luz | Até seis luzes direcionais, pontuais ou focais. Cor de fundo e iluminação ambiente via WorldEnvironment. |
| Orçamento | Até 2.048 vértices por malha, dois lotes de até 2.500 triângulos e menos de 1 MiB de modelos somando todas as cenas. O recorte pode gerar mais triângulos no desenho. Confira os descartes na prévia. |
| Coordenadas | Em metros, cada vértice transformado deve caber em [−16, 16) em relação ao pivô. Posição horizontal do pivô em [−128, 128). |

## English quick start

Open [project.godot](project.godot) in Godot 4.8 on Linux after the [desktop setup](../../README.md#render-your-first-scene). Install DejaVu Sans Bold for HUD text. Open `patio.tscn` and press F6 to move with the arrow keys. Under **Project → Tools**, choose **C3D - Prévia no PC** to render a frame or **C3D - Compilar para CelerOS** to build `build/godot/Patio/`. Set `CELEROS_ROOT` if the CelerOS checkout is outside `../CelerOS`. Building requires the ESP-IDF RISC-V compiler. Use the [experimental CLRN profile](../../README.md#build-for-celeros) only on a trusted bench device.

Open [Docas](docas.tscn) for a GridMap with rotated collision boxes, colored MultiMesh instances, a spotlight, a WorldEnvironment, a five-bone animated gull and two particle emitters. Fixed views with a character and no HUD can reuse static color and depth for 600 KiB of extra PSRAM. The 24-slot limit applies after static batching. To use another project, copy `addons/c3d`, enable the plugin and select the C3D checkout in the [export dialog](../../docs/godot-projects.md) or set `C3D_ROOT`. The exporter supports textured meshes, vertex colors, emission, skeletons with up to 24 bones and one dominant weight per vertex, one autoplay clip per player and a numeric GDScript subset. Drive the ball to the yellow marker. The Area3D in [Pátio](patio.tscn) triggers [destino.gd](destino.gd) to spawn a [ring](onda.tscn) and signal the [rotor](giro.gd) to speed up. A one-shot Timer ends both effects after 1.5 seconds. The compiler supports Vector2 and Vector3, direct editor signal connections and single-mesh PackedScene instances. Each dynamic field reserves one of the 24 object slots. Install pyserial and use **C3D - Compilar, instalar e executar** with a USB port or paired IP to replace the app on microSD and launch it. Drag to move and tap to exit.

Stay on the target for three seconds to enter [Cais](cais.tscn). Cross the green line to return. Both scenes share a single native module and model pack. The demo includes a second character on patrol, a camera parented to the player, a Control and Label HUD and short PCM sound effects. Use literal paths in `get_tree().change_scene_to_file("res://cais.tscn")`. Up to eight scenes share a model pack smaller than 1 MiB. WAV playback on the S31 is blocking, so keep effects under 250 ms and disable compression on import.

## Salas com câmeras fixas

O perfil de campanha inclui três componentes para atores e efeitos.

- [motion.gd](../../platforms/godot/addons/c3d_fixed/motion.gd) controla um `AnimationTree` plano. O adaptador envia o resultado de `transitions(errors)` no campo `fades` da malha em `models.js`. Cada origem aponta para destinos com tempos lineares em milissegundos. O método `play` da C3D aceita uma duração explícita para substituir a da árvore.
- [flight.gd](../../platforms/godot/addons/c3d_fixed/flight.gd) converte um `RigidBody3D` isolado com uma esfera de contato, impulso e material físico em poses de raiz sobre piso plano. O método `model(errors)` entrega malha e clipe ao compilador de modelos articulados.
- [shadow.gd](../../platforms/godot/addons/c3d_fixed/shadow.gd) orienta uma sombra de contato conforme as luzes pontuais. Ative `C3D_LIGHT_SHADOWS` no perfil nativo para aplicar a projeção às malhas com raio de sombra positivo.

O Salmoura usa o addon [c3d_fixed](../../platforms/godot/addons/c3d_fixed/)
em conjunto com [fixed.py](../../platforms/godot/fixed.py) e
[fixed_bake.py](../../platforms/godot/fixed_bake.py). O projeto de referência
fica no repositório independente Salmoura. Inicialize os submódulos e abra `godot/project.godot`.
O projeto inclui o addon, os fundos e os mapas de profundidade comprimidos sem perdas.
O editor alterna entre a cena lógica da sala e sua geometria, executa o
bake do Blender e chama o compilador do projeto. O jogo pode indicar
`c3d_fixed/compiler` e `c3d_fixed/preview` nas configurações do projeto.
O segundo aponta para a cena jogável com método `preview_room(id)`, usado
ao abrir uma sala com F6. Esse fluxo tem regras de execução próprias na S31.

Para habilitar a execução remota como no Salmoura, ative
`c3d_fixed/s31_export`, configure `c3d_fixed/device_manifest` com o caminho
`res://` do app.json e marque o preset CelerOS S31 como executável.
O [painel](../../platforms/godot/addons/c3d_fixed/device.gd) chama o
compilador com `--editor --godot CAMINHO` e uma ação. A opção `--devices`
devolve uma lista JSON de portas. As opções `--verify-device PORTA` e
`--deploy PORTA` recebem também `--device-status ARQUIVO` para informar
a etapa e imprimem `C3D S31 OK: mensagem` após a confirmação.
O módulo [device.py](../../platforms/godot/device.py) usa o celerctl do
SDK, de `CELERCTL` ou do PATH. A conferência lê o microSD sem reiniciar
o jogo. A instalação confere o destino e solicita a abertura após a
verificação dos arquivos. O pareamento permanece no computador.

[Scenery](../../platforms/godot/addons/c3d_fixed/scenery.gd) lê os nós
MeshInstance3D e os materiais StandardMaterial3D de cada cena. O Blender
recebe esse inventário diretamente para gerar cor e profundidade.
C3DPeca acrescenta chanfro, espessura e variante. C3DAcabamento configura
os materiais procedurais e C3DLuzDeArea mostra a direção no editor.
A assinatura considera a geometria visível da variante, materiais,
enquadramento e luzes. O verificador confere também os arquivos em disco.

Para usar o mesmo binário do Godot na compilação e no editor, ative
`c3d_fixed/pass_executable` e aceite `--godot CAMINHO` no compilador.
A função `prepare_plates` de [fixed.py](../../platforms/godot/fixed.py)
grava a cor em PNG, a profundidade em floats de 32 bits little-endian
e os metadados em `c3d.json`. Com `plates` e `packed`, `fixed_room`
valida as matrizes e as duas imagens, reutiliza o C3R1 íntegro e
recalcula os dados da cena. Use `sign_z` para projetar indicadores de
saída contra a profundidade. O Salmoura usa essa opção no projeto
portátil para exportar a partir dos próprios fundos do Godot.

O método `controls` de [author.gd](../../platforms/godot/addons/c3d_fixed/author.gd)
recebe o painel, os tamanhos mínimos por nome e as áreas permitidas.
Ele resolve as âncoras e margens dos filhos diretos sem adicionar a cena
à árvore. Devolve retângulos em pixels e registra problemas em `errors`.
O painel do Salmoura usa esses retângulos na prévia e na exportação.

Para regras sem dependências da árvore, [rules.py](../../platforms/godot/rules.py)
converte uma lista explícita de métodos de GDScript em ES5. Passe os campos
do recurso e as constantes já avaliadas pelo Godot. O modo `scalar=True`
usa operadores numéricos, divisão real e funções como `sin`, `cos`,
`atan2` e `sqrt`. Reserve esse modo para valores escalares e use operandos
reais na divisão. O projeto de referência verifica amostras das regras
nos dois ambientes e repete a prova no Duktape compilado para o PC.

Um parâmetro tipado como `Callable` permite consultar o ambiente ao longo
de uma regra. No Godot, passe o método de consulta. No ES5, passe uma função
na mesma posição. A C3D compila `livre.call(i)` como uma chamada direta.
Apenas parâmetros declarados com o tipo `Callable` aceitam essa operação.
O Salmoura usa consultas síncronas para escolher o alvo visível, verificar
o primeiro impacto e procurar passagem ao redor de obstáculos.

Para editar encontros, derive o marcador de
[encounter.gd](../../platforms/godot/addons/c3d_fixed/encounter.gd) com
`@tool`. O método `c3d_encounter()` retorna `radius` e, opcionalmente,
`start` e `hit` como `Vector2(raio_em_metros, meio_angulo_em_graus)`.
O gizmo usa +X como frente e grava o raio local em `perception`.
O exportador registra apenas valores positivos no dicionário
`perception` da sala, por índice textual do encontro ou `surge` para a maré.

O perfil de regras também suporta busca de chaves em dicionários, com
`has`, `in`, `not in` e `get(chave, padrão)`. Para adicionar métodos de
outro recurso ao mesmo módulo ES5, use `prelude=False` no segundo grupo e
escolha nomes de métodos distintos. O primeiro grupo fornece as funções
auxiliares comuns. O exemplo Salmoura usa esse fluxo para portas, objetivos,
recompensas, inventário, pistas e parte do mapa.

Ao definir `c3d_fixed/check` com o caminho `res://` de um script do projeto,
o addon oferece **C3D - Verificar campanha**. Ele executa o script com o
próprio Godot em modo headless e passa `--verificar`. O verificador deve
imprimir `OK:` ao concluir ou usar `push_error` e `quit(1)` em caso de falha.

### Navegação nas salas fixas

Para usar o perfil de navegação do Salmoura, adicione um `NavigationRegion3D` chamado **Navegacao** na origem da sala e associe `floor_map.gd` do addon `c3d_fixed`. Use camada 1, sem conexões de borda. Crie uma `NavigationMesh` com raio de 0,35 m e células de 0,05 m. Configure o mesmo tamanho de célula em `navigation/3d/default_cell_size` no projeto. O botão **Refazer piso navegável** atualiza os polígonos no editor.

O perfil gera quadriláteros a partir de caixas alinhadas em **Obstaculos**. A exportação de `author.gd` calcula as distâncias entre os vértices que contornam obstáculos. Inclua `platforms/godot/navigation.js` no adaptador e passe o mapa da sala, um cursor próprio por agente com `cost: []`, origem e destino a `navNext`. Exporte a tolerância de `NavigationAgent3D.path_desired_distance` em `map.reach`. O resultado em `agent.turn` indica que a criatura deve seguir até `agent.x, agent.y`. Se `agent.blocked` estiver ativo, pare. Caso contrário, sem curva, siga o alvo. A malha é plana, limitada a 32 esquinas e sem avoidance.

No perfil nativo, defina `C3D_NAVIGATION` ao compilar o núcleo e chame `navPrepare(map,g.handle)` ao entrar na sala. A C3D carrega as caixas já expandidas e as esquinas em milímetros. Uma máscara de 32 bits informa quais esquinas são visíveis de cada extremidade da rota. Sem essa opção, `navNext` faz o teste em ES5. O movimento e o ataque ainda devem respeitar a colisão e a linha de visão.

### Painéis desenhados em GDScript

O recurso [canvas.gd](../../platforms/godot/addons/c3d_fixed/canvas.gd)
registra caixas, discos, traços, triângulos e texto centralizado ou alinhado à esquerda. Derive dele um
script de desenho, limpe `comandos` antes de cada quadro e chame
`pintar(self)` no método `_draw()` de um Control. Use pixels inteiros e
cores RGB565. O tamanho de texto é um multiplicador da fonte da plataforma.

Para compilar, forneça a `compile_methods` a fonte da base e do script
derivado, incluindo `caixa disco traco triangulo texto legenda` na lista de métodos e
`comandos` na lista de campos. Inicialize esse campo com um array no
objeto ES5. Na placa, inclua [canvas.js](../../platforms/godot/canvas.js),
execute `c3dCanvas(System, estado.comandos)` e apresente o quadro.
O Salmoura redesenha os mecanismos a cada jogada. O teste de paridade
confere a sequência de primitivas, posições, tamanhos, cores e textos.
A rasterização das letras usa a fonte de cada destino.

Use `texto` para ancorar pelo centro e `legenda` pela esquerda, ambos
no centro vertical. Para quebrar uma linha em palavras, `compile_methods`
aceita `frase.split(" ")` com separador literal não vazio. Os casos de
`match` aceitam nomes com maiúsculas, como `"Menu"`.

O componente [orbit.gd](../../platforms/godot/addons/c3d_fixed/orbit.gd)
controla uma câmera em torno do eixo vertical. Configure a área, o alvo,
os limites de inclinação e distância e a velocidade em graus por segundo
com `iniciar`. Passe a `atualizar` um novo array de até dois pontos
`[id, x, y]` e o intervalo em milissegundos. Use a mesma ordem de dedos
enquanto o gesto durar. O retorno verdadeiro sinaliza um toque longo
uma vez por gesto. `posicao()` devolve um vetor da C3D. No Godot, use
`Vector3(p[0], p[2], -p[1])` e mire em `Vector3(0, alvo, 0)`.

Configure `c3d_fixed/gallery` com o caminho de uma pasta `res://` para
habilitar **C3D - Galeria de desafios**. Cada cena `.tscn` da pasta deve
ter uma raiz Control com tamanho definido. As prévias usam os próprios
nós em modo de editor e são descartadas ao fechar. O método opcional
`titulo_galeria()` fornece o nome de exibição. A busca também reconhece
o nome do arquivo. Enter abre o primeiro resultado na vista 2D.
