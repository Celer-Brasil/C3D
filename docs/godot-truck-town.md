# Truck Town no C3D

A demonstração [Truck Town](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/truck_town) exercita veículos, seleção de opções e uma cidade com colisões estáticas. O [teste](../tests/godot_truck_town.py) verifica cada arquivo contra a revisão indicada no [manifesto](../tests/fixtures/truck_town/files.json). O projeto de origem permanece intacto. Os testes usam cópias temporárias, incluindo cenários menores para isolar regressões.

## Projeto completo

```sh
.venv/bin/python tests/godot_truck_town.py --original --all --output build/truck-town
```

O teste acrescenta `c3d.export.json` à cópia do jogo. Mantém as cinco cenas e os cinco scripts originais. O compilador gerou 34 funções nativas. A pasta de saída inclui o projeto editável, os executáveis de Linux e Windows, o APK de depuração do Android e `truck-town.zip` para a S31. Extraia o ZIP e instale a pasta inteira `NTruckTown` no microSD. Use o firmware com o [carregador de 12 MiB](godot-native-app.md#limites-do-carregador) e áudio AUD1.

Os atalhos de toque do perfil completo seguem esta ordem de cima para baixo.

| Lado esquerdo | Lado direito |
|---|---|
| Virar à esquerda | Turbo |
| Virar à direita | Ré |
| Alternar câmera | Ligar ou desligar faróis |

Na versão Linux, a inicialização sem janela completou 90 quadros. No emulador Android 36.1, a minivan rodou à noite, alternou entre as vistas externa, interna e aérea, desligou os faróis e voltou ao menu. A versão Windows foi exportada sem teste de execução.

No PC, o teste seleciona o horário noturno e monta e desmonta os três veículos. Verifica a liberação de juntas, sinais e áudio a cada volta ao menu. A comparação usa um segundo de aceleração no Godot 4.8 com Jolt e no APP1 com Bullet. O arquivo `original.json` traz as posições, os ângulos de câmera e a transição de intensidade dos faróis.

| Veículo | Juntas | Diferença de posição |
|---|---:|---:|
| Minivan | 0 | < 0,0001 m |
| Carreta | 1 | 0,0393 m |
| Guincho | 6 | 0,0107 m |

O teste nativo pressiona e arrasta sobre o atalho de câmera e combina direção e turbo com dois dedos. As nove mudanças de câmera coincidiram com o Godot em modo e estado de `top_level`. O teste também confere a posição e os eixos da câmera no rasterizador. Os três ângulos iniciais coincidiram dentro de 0,01 grau. As 15 amostras dos faróis coincidiram dentro de 0,00001, incluindo o fim do Tween que oculta as duas luzes. A vibração do controle e do aparelho permanece sem efeito na S31.

O exportador reduziu os 43.200 triângulos visuais para 24.651, preservando os colisores. Distribuiu 40 malhas estáticas em 97 setores, manteve 30 permanentes e exportou 17 luzes. Com 17 m de alcance mínimo, o cálculo de sobreposição estimou até 11.568 triângulos simultâneos. O orçamento de envio e a capacidade do rasterizador são de 12.000 triângulos. A resolução interna é de 256 × 150. O cartão guarda 233.145 bytes de recursos em duas partes e 703.025 bytes de áudio em seis partes.

A exportação com os seis atalhos, a pista e o chassi corrigidos usou 750.508 bytes de imagem, 4.585.776 de BSS e 5.336.320 no bloco alinhado. Instale diretamente no microSD. O banco de áudio ultrapassa a cota de recursos da loja, independente do limite de memória do módulo.

### Altura da pista

A redução anterior movia a pista visível para cima dos colisores nas rampas. O exportador agora preserva as bordas de superfícies estáticas extensas e usa uma tolerância de simplificação de 4 cm em unidades de mundo. Os lotes de até 680 triângulos agrupam faces próximas pelo eixo horizontal de maior extensão. Isso permite selecionar setores por distância sem deslocar o carro nem alterar a suspensão.

O [teste da minivan](../tests/fixtures/truck_town/original.cpp) percorre 95 quadros de 140 ms, com até oito passos de física por quadro. Em cada contato compara a altura atingida pelo raio da roda à superfície renderizável mais próxima na mesma coordenada horizontal. A leitura do APP1 no PC usa o modelo empacotado e os setores ativos. Uma diferença acima de 5 cm reprova o percurso. Veja `terrain` em `original.json`, `climb.png` e `descent.png`.

| Medição no PC, 245 contatos | Antes | Depois |
|---|---:|---:|
| Maior diferença absoluta | 82,56 cm | 2,07 cm |
| Média absoluta | 20,39 cm | 0,085 cm |
| Contatos com diferença acima de 5 cm | 118 | 0 |

As amostras da física coincidiram entre as duas execuções, inclusive nos dez quadros no ar. Os resultados cobrem esse percurso da minivan.

### Inércia e contato do chassi

O campo `route` compara a posição da minivan no APP1 com a do Godot 4.8 usando Jolt a cada oito passos de 120 Hz. O primeiro erro aparecia antes da rampa. A caixa de colisão fica 58,8 cm acima do centro de massa, mas a aproximação pela caixa envolvente ignorava esse deslocamento. Para corpos formados por caixas com centro de massa configurado, o C3D distribui a massa pelo volume, considera a rotação de cada caixa e aplica o teorema dos eixos paralelos. Valores positivos de inércia explícita ainda prevalecem por eixo. O Bullet recebe a diagonal local do tensor, sem os termos cruzados.

No primeiro impacto, o Jolt sustentava a borda dianteira em dois pontos. O Bullet aplicava um impulso fora do centro, induzindo uma rotação lateral. Para contatos de caixa de veículo com malha triangular, o C3D usa até seis perturbações do Bullet quando há menos de dois pontos e limita o arredondamento das caixas a 1 mm, mantendo as dimensões externas. A mudança aguarda um passo sem contatos do chassi para preservar a recuperação de sobreposições iniciais. A carreta e o veículo rebocado pelo guincho começam em interseção com a casa.

### Sobreposição inicial e colisão com triângulos

Na partida da carreta, o Jolt registrou contatos com `TownModel/Houses/House04` na segunda caixa do reboque. O Bullet gerou normais para cima e para baixo ao mesmo tempo. A nova verificação de orientação usa o centro da forma convexa no espaço da malha, respeita `backface_collision` e mantém o tratamento próprio dos mapas de altura. A recuperação de penetração em malhas usa correções de posição e rotação separadas da velocidade. Quando a face de uma caixa está paralela e cabe inteiramente sobre um triângulo, os quatro cantos sustentam a caixa desde o primeiro impacto. Nas bordas, o Bullet continua calculando o contato.

Na [prova isolada](../tests/dynamics_native.js), uma caixa e uma esfera atingem um triângulo por cima e por baixo a 3 m/s, sem gravidade nem restituição. Ambos atravessam o verso da face unilateral. Nos impactos bloqueados, a velocidade vertical residual após um segundo ficou abaixo de 0,001 m/s. A caixa ainda pode repousar até 2 cm dentro do plano com a tolerância desse perfil.

| Diferença após um segundo no PC | Antes | Com orientação das faces | Com recuperação de penetração |
|---|---:|---:|---:|
| Carreta | 51,73 cm | 29,91 cm | 3,93 cm |
| Guincho | 12,01 cm | 9,92 cm | 1,07 cm |

Os limites do teste de partida passaram de 65 para 8 cm na carreta e de 15 para 4 cm no guincho. Na minivan, o limite permanece em 2 cm. Depois do salto, o ajuste de recuperação aumentou a distância entre os dois motores no fim da rota.

| Minivan no PC | Pista corrigida | Com inércia corrigida | Com contato da borda | Com recuperação de penetração |
|---|---:|---:|---:|---:|
| Máximo nos primeiros 288 passos | 3,68 mm | 0,19 mm | 0,19 mm | 0,19 mm |
| Passo 296 | 3,45 cm | 0,79 cm | 0,22 cm | 0,22 cm |
| Passo 360 | 32,35 cm | 12,36 cm | 1,22 cm | 1,22 cm |
| Passo 760 | 10,30 m | 6,85 m | 4,96 cm | 12,64 cm |

O teste exige desvios inferiores a 2 mm até o passo 288, 5 cm até o 360 e 25 cm no percurso inteiro. O pico medido nos 95 pontos foi de 12,64 cm em 3D e 3,53 cm na vertical. Houve 264 contatos de roda com o solo e 24 quadros no ar. A maior diferença de altura entre o terreno empacotado e os pontos de contato foi 0,79 mm. A trajetória mudou, por isso estes contatos diferem dos 245 usados na comparação isolada da geometria.

O teste também lê a altura do centro de cada `VehicleWheel3D` no mesmo passo em ambos os motores. Em 380 leituras, houve quatro divergências sobre a existência de contato. Nos 263 contatos em comum, o centro da roda no APP1 ficou entre 5,22 cm abaixo e 5,66 cm acima do Godot, com diferença absoluta média de 1,00 cm. Veja `route.wheel_height` e `route.max_vertical_error_m` no JSON. Essas leituras dos nós não medem a oclusão de cada pixel do pneu.

Na medição anterior na S31, o menu abriu com 26 nós e zero bytes de heap Duktape para o aplicativo. A carreta abriu com 307 nós e o guincho com 323. Os dois voltaram ao menu com 26 nós. Houve interrupções no fornecimento de áudio durante o teste.

### Pneus durante a compressão da suspensão

Para comparar o desenho original com o ajuste de contato, execute as duas variantes no PC.

```sh
.venv/bin/python tests/godot_truck_town.py --original --output build/town/contactBase
.venv/bin/python tests/godot_truck_town.py --original --fit-wheels --output build/town/contact
```

No editor, marque **Ajustar pneus ao piso**. O campo correspondente em `c3d.export.json` é `"wheel_visual_contact": true`. Por padrão o aplicativo segue a posição do nó do Godot. Quando a opção está ativa, a C3D calcula a distância mínima dos vértices da roda ao plano de contato do raio. Se um vértice atravessa o plano, desloca as malhas da roda ao longo da suspensão, respeitando o curso e o raio. O ajuste só ocorre com contato e incidência de até 60 graus em relação à normal. Em terrenos divididos em setores, o APP1 verifica também os vértices próximos ao piso após o primeiro ajuste. Em cada vértice, consulta a face empacotada mais próxima na vertical e calcula quanto falta deslocar ao longo da suspensão. A faixa de consulta mede 20% do raio, limitada a 5 cm. A segunda etapa ignora paredes, superfícies com inclinação acima de 60 graus e diferenças menores que 0,5 mm. O curso disponível e o raio continuam limitando o deslocamento total.

O diagnóstico mede duas grandezas distintas. Em `route.tire_plane`, a malha original do Godot chegou 15,39 cm abaixo do plano tangente local. A malha do APP1 sem ajuste chegou 11,54 cm abaixo do próprio plano. Em quinas e rampas esse plano pode se afastar da pista. Por isso, `route.tread` também compara cada vértice da roda com a superfície mais próxima na vertical, usando os triângulos empacotados da C3D. A tabela usa essa segunda medida nos 264 contatos da minivan.

| Medição no PC | Original | Com ajuste |
|---|---:|---:|
| Maior penetração | 119,53 mm | 1,59 mm |
| Média de penetração, contando folgas como zero | 30,61 mm | 0,16 mm |
| Contatos com mais de 5 mm de penetração | 211 | 0 |
| Maior folga | 22,97 mm | 22,97 mm |

As 95 posições do chassi coincidiram entre os dois APP1. Também coincidiram os contatos, os valores lidos dos nós das rodas e a sequência de câmeras. As capturas laterais dos quadros 36, 56 e 73 mostram a rampa e os pousos sem alterar a simulação. O ajuste pode aproximar o pneu do para-lama durante a compressão máxima. Ele não altera a colisão da carroceria, o comportamento no ar ou a física do Godot. O custo adicional na S31 ainda precisa de medição.

### Carroceria e colisores

O campo `route.shell` mede os vértices da carroceria separadamente das rodas nos mesmos 95 quadros. O teste no Godot lança raios verticais contra as colisões da fase excluindo o próprio veículo. O APP1 consulta as faces do piso empacotado. Os mínimos foram −14,89 cm no Godot e −14,99 cm no APP1, ambos no quadro 38. No quadro 56, foram −6,94 e −8,34 cm. São medidas de interseção da malha visual, não da caixa física. A opção de pneus preserva a posição da carroceria, inclusive quando parte da frente atravessa o piso.

### Comparação na S31

Acrescente `--still` aos dois comandos de exportação do teste de pneus. Para cada versão, instale o conteúdo de `truck-town-still.zip` no SD e capture o log desde a abertura. O diagnóstico seleciona a minivan, simula oito passos por quadro e mantém a vista lateral do quadro 56 por 24 segundos para a leitura da tela. Ele encerra após o quadro 94. O teste varre os vértices da roda e os triângulos ativos a cada contato, por isso o tempo de execução não representa o jogo normal.

Guarde os registros `TIRES` de cada execução em arquivos separados. O comparador verifica dez amostras cumulativas da posição X em milímetros, dos contatos e dos quadros sem contato, além da redução da penetração.

```sh
python3 tests/godot_truck_contact.py original.log ajustado.log
```

No CelerOS 1.22.0, o diagnóstico nativo iniciou com 26 nós no menu, 290 na cidade e zero bytes de heap Duktape do aplicativo. Na S31, as três execuções registraram 268 contatos, 21 quadros sem contato e nenhum ponto sem leitura do piso. As dez amostras cumulativas coincidiram em posição X arredondada ao milímetro, contatos e quadros no ar.

| Medição na S31 | Sem ajuste | Plano tangente | Plano e triângulos |
|---|---:|---:|---:|
| Maior penetração do pneu | 122,126 mm | 24,119 mm | 1,249 mm |
| Contatos acima de 5 mm | 218 | 3 | 0 |

A captura parada do quadro 56 mudou 12.736 pixels entre a primeira e a última versão. A trajetória na S31 divergiu da do PC após a rampa. Os totais de contatos devem ser comparados dentro da mesma plataforma. O diagnóstico com consulta de todos os vértices registrou interrupções de áudio. Houve também falhas na abertura após alternar aplicativos. A maior região livre de PSRAM caiu a 5.242.880 bytes para um diagnóstico que precisava de 5.339.584. Reiniciar a placa liberou espaço contíguo.

### Desempenho do projeto completo

Antes de eliminar o desenho de botões totalmente transparentes, com `C3D_PROFILE=1`, a minivan abriu com 290 nós, voltou aos 26 iniciais e reproduziu 146.707 amostras sem falta de áudio nessa execução. A placa manteve o orçamento de 12.000 triângulos, sem descarte por capacidade.

| Quadros | FPS | Pico enviado | Pico visível | Desenho 3D | Interface |
|---:|---:|---:|---:|---:|---:|
| 19 | 6,04 | 8.378 | 2.142 | 55,91 ms | 41,68 ms |
| 18 | 5,88 | 8.282 | 2.299 | 57,61 ms | 42,72 ms |
| 18 | 5,79 | 8.282 | 2.386 | 61,35 ms | 43,10 ms |

A execução ficou perto de 5,9 FPS, abaixo da meta de 46,2 FPS. A interface sozinha consumiu mais que os 21,65 ms disponíveis por quadro nessa meta. O perfil executou oito passos de física por quadro, com 46 a 48 passos por segundo de tempo real frente aos 120 configurados no projeto.

O jogo usa três áreas transparentes de direção e ré. O APP1 agora mantém a detecção de toque e pula o desenho quando o alfa efetivo é zero. Na minivan à noite, em um teste isolado no PC com quatro lotes de 100 repinturas por variante, o custo médio de desenhar os controles e atalhos passou de 658 para 122 µs. O quadro RGB565 ficou idêntico. Essa comparação exclui física, desenho da cidade e apresentação da tela e não estima o FPS da placa.

Na S31, depois da melhoria de interface e **antes** da correção do terreno, três janelas completas de 23, 23 e 21 quadros renderizaram a 7,36, 7,40 e 6,72 FPS. A média agregada passou de 5,90 para 7,16 FPS. A interface caiu de 42,48 para 12,73 ms por quadro. O desenho 3D consumiu 59,46 ms e a física 21,36 ms. Não houve descarte por capacidade nem falta de áudio em 338.705 amostras. Foi preciso reiniciar a placa porque o maior bloco livre era de 5.111.808 bytes e o módulo instrumentado pediu 5.115.136.

Com a pista corrigida, antes da revisão do chassi, três janelas de 20, 20 e 23 quadros registraram 6,62, 6,48 e 7,51 FPS na S31. A média agregada foi de 6,87 FPS, com 28,77 ms de física, 57,82 ms de desenho 3D e 12,56 ms de interface por quadro. O pico foi de 9.347 triângulos enviados e 2.786 visíveis, sem descartes por capacidade. Foram reproduzidas 235.281 amostras sem falta de áudio. A captura em movimento misturou quadros, por isso a verificação de altura usa o replay no PC.

## Menu, cidade e minivan

```sh
.venv/bin/python tests/godot_truck_town.py --city --trees --all --output build/truck-portal
```

O teste baixa os arquivos da revisão fixada e monta **Truck Portal** em uma pasta temporária. Ele mantém o modelo glTF da cidade, os colisores, a minivan, o marcador de partida, a tela de carregamento e o script original do velocímetro. O escapamento usa as 125 partículas, a textura e as curvas do emissor original. A barra do turbo usa as texturas, as trilhas de animação e a lógica de carga e força do projeto original. Selecione a minivan. Na S31 a aceleração é automática. Os botões à esquerda viram o carro, o superior direito aciona o turbo e o inferior direito engata a ré. Toque na velocidade para alternar entre m/s, km/h e mph e use **Back** para voltar. A seleção do horário altera o céu, a névoa e a luz direcional. O script original oculta a opção SDFGI na C3D e devolve o foco à minivan ao voltar da cidade. O nó `Decal` original projeta a sombra da minivan sobre a rua. A opção `--trees` inclui as cinco árvores do glTF com as cápsulas de colisão originais. As folhas usam cobertura ordenada para aproximar a transparência. O controle de volume e o botão de mudo usam o AudioServer do projeto. Postes, caminhões articulados, vibração e o atalho da buzina estão fora deste teste.

O arquivo `truck-portal-godot.zip` contém o projeto editável. Extraia-o em uma pasta chamada `truck-portal`. As opções de tela, toque, Bullet, microSD e renderizador Android estão em `c3d.export.json`. Com o ambiente do [guia APP1](godot-native-app.md) configurado, o comando abaixo gera os quatro pacotes a partir da pasta extraída.

```sh
.venv/bin/python platforms/godot/export.py truck-portal --all build/saidas
```

Linux e Windows usam os modelos de lançamento do Godot. Android usa o APK de depuração. O ZIP do CelerOS inclui o módulo APP1, dois arquivos de geometria e interface e seis de áudio. Use um firmware com suporte ao banco AUD1 e ao carregador de pelo menos 1 MiB. Para testar na S31, instale a pasta completa `NTruckPortal` do ZIP no SD.

### O que comparar

- `audio.json` compara a duração do motor e dos quatro ambientes, o tom e o ouvinte. Ao fim do primeiro segundo o tom foi 0,33410 no Godot e 0,33258 no C++. No Godot 4.8, o segundo ajuste de horário em `set_deferred` reatribui o fluxo e interrompe a reprodução automática do ambiente. O teste exige esse mesmo estado no APP1 e aciona o ambiente explicitamente em seguida.
- `city.json` contém as três viagens no Godot com Jolt e no C++ com Bullet. A verificação cobre a opção de horário e a posição mundial após um segundo, com tolerância de 5 cm. No ensaio de referência o maior desvio foi de 2,48 mm. O teste adicional retira a minivan da árvore, recoloca-a no marcador e, em outra viagem, deixa o chassi cair de teto sobre a rua.
- `audio.json` compara a duração dos quatro sons ambientes e do motor, o ouvinte atual e o tom do motor após um segundo. A C3D testa também o controle de volume, o mudo, a atenuação por distância, a buzina por chamada direta, os impactos aleatórios sem repetição consecutiva, o limite de três impactos simultâneos e a liberação das vozes ao voltar ao menu.
- `environment.json` compara a noite selecionada no menu e a sequência amanhecer, dia, entardecer e noite aplicada à mesma instância. O teste verifica o topo do céu, o horizonte, o polo inferior, as cores da névoa e da luz com tolerância de um nível por canal. Para energia e direção solar a tolerância é de 0,00001. Os quatro PNGs usam a mesma pose e o mesmo instante de simulação. Ao voltar à noite, todos os pixels precisam coincidir com a captura inicial.
- `speedometer.txt` registra as 24 combinações de unidade e velocidade testadas. A comparação exige texto e cor ABGR32 iguais. O script usa um gradiente sRGB e altera a cor por `add_theme_color_override`.
- `boost.json` compara oito amostras da viagem com um segundo de turbo e meio segundo de recarga. A carga cai de 10 para 7 e volta a 7,5. Após a rampa o desvio de posição entre Jolt e Bullet no plano XY cresce de 12,6 cm em um segundo para 60,5 cm em 1,5 segundo. A comparação do painel usa dez instantes iguais da animação, inclusive antes e depois do retorno ao início. Aceita erro inferior a 0,000001 radiano e até um nível por canal de cor.
- `exhaust.png` mostra as partículas com a minivan temporariamente imobilizada no teste. Em `cleared.png`, o emissor foi desligado por mais de um ciclo. O teste também compara uma imagem com e sem o emissor visível durante a viagem para conferir que a camada é restaurada.
- Com `--city --still`, o teste gera `truck-portal-still.zip`. Esse diagnóstico usa o mesmo identificador da versão jogável, dirige por um segundo e aciona o turbo por 250 ms. Ele libera o toque simulado e pausa a cena para a captura em blocos de linhas da S31. Compare a imagem com `held.png`. O toque no velocímetro continua ativo. Use o gesto de saída do sistema para encerrar o diagnóstico.

### Medição com áudio e foco na S31

Na S31 a 320 MHz, o APP1 instrumentado ocupou um bloco contínuo de 4.105.600 bytes. A árvore passou de 24 para 169 nós e depois voltou aos 24 iniciais. A captura do menu após a viagem coincidiu com a inicial. O banco AUD1 abriu pelo microSD e a fila registrou 185.101 amostras, com sinal PCM presente e zero faltas. O heap Duktape do aplicativo permaneceu em zero.

| Quadros | FPS | Pico enviado | Pico visível | Desenho por quadro | Física por quadro |
|---:|---:|---:|---:|---:|---:|
| 24 | 7,67 | 10.959 | 2.675 | 62,78 ms | 20,21 ms |
| 23 | 7,56 | 9.940 | 2.545 | 61,87 ms | 19,00 ms |
| 24 | 7,67 | 8.855 | 2.485 | 60,17 ms | 18,89 ms |
| 21 | 6,81 | 9.367 | 2.707 | 60,51 ms | 28,63 ms |
| 20 | 6,62 | 10.195 | 2.641 | 63,72 ms | 30,45 ms |

As cinco janelas somam 112 quadros em cerca de 15,4 segundos, média de 7,27 FPS. Nenhum triângulo foi descartado por falta de espaço nos 3.400 reservados após recorte. O orçamento de origem foi de 12.000, com teto previsto de 11.916 na seleção por distância. A apresentação levou 31,5 ms em média na janela de três segundos. Tanto a apresentação como o desenho ultrapassaram individualmente os 21,65 ms disponíveis para 46,2 FPS. A física solicitada a 120 Hz entregou de 53,03 a 61,42 passos por segundo com limite de oito por quadro.

A versão jogável usou uma imagem de 557.640 bytes, arquivo CLRN de 562.172 bytes e bloco de 4.101.696 bytes. As duas viagens adicionais registraram 44.819 amostras no modo diurno e 166.678 com o mudo acionado ao amanhecer. Não houve falta na fila em nenhuma delas. Os menus antes e depois de cada viagem foram idênticos. A captura pelo depurador durante a viagem ao amanhecer apresentou linhas desalinhadas. A captura em movimento não serve como referência visual e a causa não foi isolada. Use o diagnóstico pausado para comparar pixels.

### Medição anterior com áudio na S31

O primeiro ensaio com áudio usou uma imagem de 553.320 bytes na versão jogável. O firmware registrou o APP1 no SD com zero bytes de heap Duktape e 24 nós no menu, 169 na cidade e 24 no retorno. Foram carregados 255.601 bytes de geometria e interface e um banco AUD1 de 693.210 bytes. O perfil com áudio registrou sinal com volume ativo e silêncio com o mudo acionado. Nas três viagens finais dessa versão, a fila PCM registrou zero faltas em 157.195, 59.918 e 42.516 amostras respectivamente. A verificação é digital e não mede a qualidade acústica do alto-falante.

Com 12.000 triângulos de origem e reserva de 3.700 após recorte, quatro janelas do perfil a 320 MHz registraram 7,60, 7,67, 7,62 e 6,86 FPS. A média foi de aproximadamente 7,44 FPS em 91 quadros. O pico foi de 10.959 triângulos enviados e 2.707 visíveis, sem descarte por falta de espaço. Desenhar levou de 59,56 a 62,38 ms por quadro. A apresentação pelo sistema levou 28,5 ms em média. A física efetiva variou de 54,88 a 61,42 passos por segundo. A meta de 46,2 FPS admite 21,65 ms por quadro.

Essa versão precedeu o foco e o segundo ajuste de horário do script original. Com essas mudanças, uma tentativa de abrir uma imagem de 557.480 bytes encontrou um bloco máximo de PSRAM de 4.128.768 bytes para uma solicitação de 4.131.840. O perfil atual reserva 3.400 triângulos após o recorte e mantém o orçamento de origem e todos os colisores.

### Medição anterior com árvores e quatro horários, sem áudio

A Guition S31 a 320 MHz, com CelerOS 1.22.0, abriu o APP1 pelo microSD com 21 nós no menu e 161 na cidade. O log registrou zero bytes de heap Duktape para o aplicativo. A imagem jogável ocupa 543.412 bytes. O módulo com cabeçalho e relocações ocupa 547.884 bytes e os dois arquivos de recursos somam 255.394 bytes. O bloco de imagem e BSS ocupa 4.169.792 bytes e deixa 24.512 bytes livres até o limite de 4 MiB do firmware da época. Use o carregador de 1 MiB e a instalação local no SD.

O orçamento de 12.000 triângulos antes da projeção e a reserva de 4.600 após o recorte são independentes. Com o horário diurno e aceleração automática, as quatro janelas consecutivas registraram os valores abaixo. O pico previsto pelo exportador foi de 11.916 triângulos simultâneos. A placa não descartou triângulos por falta de espaço nesse percurso.

| Quadros | FPS | Pico enviado | Pico visível | Desenho por quadro | Física por quadro |
|---:|---:|---:|---:|---:|---:|
| 24 | 7,72 | 10.959 | 2.675 | 60,50 ms | 18,75 ms |
| 24 | 7,68 | 9.940 | 2.545 | 59,27 ms | 18,33 ms |
| 23 | 7,51 | 8.829 | 2.437 | 58,00 ms | 18,37 ms |
| 21 | 6,96 | 9.367 | 2.743 | 59,61 ms | 28,61 ms |

Os 92 quadros deram aproximadamente 7,47 FPS. A apresentação levou 33,7 ms em média na janela de três segundos do sistema. Tanto a apresentação quanto o desenho, individualmente, excedem os 21,65 ms disponíveis por quadro para atingir 46,2 FPS. A física alcançou de 55,68 a 61,77 passos por segundo com limite de oito por quadro e frequência solicitada de 120 Hz.

A versão jogável voltou ao menu após viagens de dia, ao amanhecer e ao entardecer. No diagnóstico noturno pausado, a captura RGB565 da S31 diferiu em 16 de 614.400 pixels do C++ no PC. O indicador marcou 9,1 m/s e a carga foi de 9,25. A comparação usa um instante fixo porque a captura remota em movimento pode reunir partes de vários quadros.

### Medição anterior com árvores e luz fixa

Na Guition S31 a 320 MHz com CelerOS 1.22.0, a árvore passou de 21 para 159 nós. A C3D reduziu 35.467 triângulos visuais para 13.902 e preservou os colisores. Após a divisão em 77 setores ficaram 14.100 triângulos no mundo e um máximo estimado de 11.916 simultâneos, com alcance mínimo de 44 m. O orçamento é de 12.000 antes do recorte e 4.600 depois. A reserva de triângulos com coordenadas de textura subiu de 1.024 para 2.048 para evitar que as folhas perdessem o recorte alfa.

O pacote jogável usa 522.792 bytes de imagem e 4.142.592 bytes no bloco contíguo. Restam 51.712 bytes nesse bloco. O módulo com cabeçalho e relocações tem 527.264 bytes e excedia o limite de publicação da Loja na época. Use instalação direta no SD. A versão com telemetria requer o [carregador de 1 MiB](godot-native-app.md).

```sh
C3D_PROFILE=1 .venv/bin/python tests/godot_truck_town.py --city --trees --output build/truck-perfil
```

As três primeiras janelas de viagem, com 24 quadros cada, registraram 7,75, 7,68 e 7,73 FPS. A média foi de 7,72 FPS. Os picos foram 10.959 triângulos enviados e 2.675 visíveis, com zero descartes por capacidade nessas janelas. O cenário levou de 54,1 a 54,9 ms, a interface cerca de 10 ms e o sistema mediu 38,7 ms de apresentação em três segundos. A física atingiu de 61,44 a 62,03 passos por segundo.

No teste nativo no PC, compare `with-decal.png` com `no-decal.png` e `no-trees.png`. Ocultar a sombra mudou 1.760 pixels e ocultar as árvores mudou 3.904. A verificação exige restauração exata ao reexibir os nós.

Na placa, a versão jogável sem telemetria passou duas vezes pelo ciclo de 21 nós no menu, 159 na cidade e 21 no retorno. As duas capturas do menu após o retorno foram idênticas à primeira. O log registrou `app heap Duktape=0`. No diagnóstico gerado com `--city --trees --still`, 16 dos 614.400 pixels da captura RGB565 diferiram do quadro pausado no C++ do PC. Essa comparação usa a mesma cena e a mesma sequência de entrada, com o renderizador da C3D em ambos os destinos.

### Medições anteriores sem árvores

Com `C3D_PROFILE=1`, o log distingue o custo do jogo, os passos de física, as faces processadas e os descartes do rasterizador. A meta de 46,2 FPS dá 21,65 ms por quadro. A minivan usa física configurada a 120 Hz com no máximo oito passos por quadro. Abaixo de 15 FPS a simulação perde tempo em relação ao relógio real.

No teste da Guition S31 a 320 MHz, com CelerOS 1.22.0, o carregador registrou `app heap Duktape=0`. A árvore passou de 21 para 107 nós com o escapamento. A cena ampliada tem 67 setores com alcance mínimo de 49 m. O exportador estimou até 11.657 triângulos simultâneos para o orçamento de 12.000. Os picos observados variam com a câmera.

| Ensaio no SD | FPS em três janelas de cerca de 3 s | Tempo médio da interface por quadro |
|---|---|---|
| Cidade reduzida, contorno por cópias | 7,99 · 8,16 · 8,43 | 28,5 ms |
| Mesma cidade, contornos pré-calculados | 9,32 · 9,80 · 9,34 | 9,8 ms |
| Cidade ampliada, escapamento ativo e 5.600 triângulos após recorte | 9,17 · 9,02 · 8,69 | 9,7 ms |

Na viagem de referência com a cidade ampliada, o aplicativo completou 83 quadros em cerca de 9,26 segundos. O pico foi de 9.335 faces enviadas e 2.199 triângulos visíveis por quadro. O contador de descartes por capacidade ficou em zero. A câmera percorreu apenas uma parte da cidade. O ensaio não comprova o desempenho com 12 mil faces visíveis.

No diagnóstico com a cena pausada após 75 quadros de condução, a captura RGB565 da placa diferiu em 16 dos 614.400 pixels da imagem gerada pelo mesmo C++ no PC. O log da placa registrou posição X de 30,198 m, carga de 9,25 e rotação de 0,137 rad no texto do turbo. O velocímetro mostrou 9,1 m/s, 33 km/h e 20 mph ao alternar as unidades. Essa comparação verifica um quadro específico e não mede a fidelidade visual ao renderizador do Godot.

O desenho do cenário levou de 41,8 a 45,8 ms por quadro. A física executou entre 69,58 e 73,37 passos por segundo. O `celerctl top` mediu 31,8 ms de apresentação em uma janela de três segundos. A apresentação está fora do tempo registrado pelo APP1. A média de 8,96 FPS ficou abaixo da meta de 46,2 FPS.

O ensaio seguinte com a sombra da minivan, ainda sem árvores, registrou 9,15, 8,94 e 8,61 FPS. A viagem usou 108 nós e dois arquivos de recursos no SD, com 255.394 bytes no total. Para repetir a medição com telemetria, use o comando abaixo e selecione a minivan sem tocar nos controles durante dez segundos.

```sh
C3D_PROFILE=1 .venv/bin/python tests/godot_truck_town.py --city --output build/truck-perfil
```

## Pista de controle e painel isolado

Configure o Godot, o GDNC e o SDK do CelerOS conforme o [guia APP1](godot-native-app.md). Na raiz do C3D, rode o comando abaixo. Para usar uma cópia local, acrescente `--local /caminho/para/godot-demo-projects`.

```sh
.venv/bin/python tests/godot_truck_town.py --all
```

O diretório `build/truck-town` recebe o projeto Godot da pista, o aplicativo CelerOS com `assets.bin`, os executáveis de PC, o APK de depuração, capturas nativas e `reference.json`. Sem `--all`, o teste dispensa os modelos de exportação dos outros sistemas. O perfil APP1 usa física a 120 Hz, geometria compacta, 896 KiB para o Bullet e escala de renderização 4.

- **Truck Drive** conserva a malha, a colisão, as quatro rodas, os parâmetros de suspensão e os trechos de direção, aceleração, ré e câmera externa da minivan. A pista delimitada substitui a cidade. A aceleração é automática na tela de toque. Use os controles da esquerda para esterçar e o inferior direito para frear e dar ré. No PC, use as ações originais do projeto.
- **Menu** usa os painéis de horário e de opções da cena de seleção. O teste alterna opções, repete a seleção, verifica a caixa independente e muda a seleção por script. Compara a ordem dos sinais e os valores de `button_pressed` com o Godot. Essa cena é testada separadamente da pista.

O C++ nativo aplica `engine_force`, `steering` e `brake` às rodas e atualiza suspensão, orientação e rotação. O teste no PC executa o mesmo código do APP1 com sanitizadores e compara 12 amostras em seis segundos com Godot/Jolt. O JSON registra quadro, posição XYZ, velocidade XYZ, direção, força, número de rodas em contato e RPM da primeira roda. O campo `errors` contém as diferenças de posição, módulo da velocidade, direção, força e RPM. O Bullet pode divergir do Jolt na curva. As tolerâncias estão em `compare()` e se aplicam só a essa trajetória.

## Ensaio na S31

Com `C3D_PROFILE=1`, o log informa o chassi, a quantidade de rodas em contato, RPM da primeira roda, direção em milirradianos e força do motor. O valor de RPM mantém o sinal. A força pode voltar a ser positiva antes de o veículo parar de andar para trás.

Em uma Guition S31 com CelerOS 1.22.0, o aplicativo de 60 nós iniciou pelo SD com `app heap Duktape=0`. Quatro intervalos de três segundos registraram de 19,57 a 20,60 FPS. Ao acionar a ré, a leitura chegou a −414 RPM. Após a retomada, uma amostra de curva registrou 543 RPM, 312 mrad e quatro rodas com contato. Esses valores são da pista de teste com telemetria ativa.
