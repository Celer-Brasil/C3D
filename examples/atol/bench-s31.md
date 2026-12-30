# Atol na Guition S31

Medição física por Wi-Fi com o CelerOS 1.22.0, API 70, CPU de 320 MHz e aplicativos no armazenamento interno. Dois núcleos, troca sincronizada de buffers, 3D em 512 × 300 ampliado 2× e HUD em 1024 × 600. A placa reproduz gestos gravados. Os intervalos incluem simulação, JS, pintura, instrumentação e apresentação. As rodadas de navegação, combate e praia em tempo real usam o relógio do aparelho. As demais usam passos de simulação de 20 ms e medem o tempo efetivamente gasto para apresentar os quadros.

## Vegetação, alinhamento e céu em cache

Na S31, o núcleo passou de **13,61 para 13,20 ms por quadro** em média, uma redução de 3,0%. Nos 948 quadros dos trechos do Farol e da Pedreira, a média caiu de 14,60 para 13,71 ms, uma redução de 6,1%. O preparo inicial da expedição subiu de 205,86 para 216,13 ms. As duas versões desenharam 10.000 triângulos em cada quadro medido, sem descartes por capacidade.

| Trecho | Quadros por versão | Núcleo antes (ms) | Núcleo depois (ms) | FPS antes | FPS depois |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combate | 572 | 14,19 | 14,03 | 45,60 | 45,83 |
| Navegação | 656 | 12,58 | 12,44 | 45,63 | 45,84 |
| Farol e oficina | 607 | 14,49 | 13,60 | 45,94 | 46,09 |
| Canal | 466 | 12,34 | 12,22 | 44,83 | 45,10 |
| Pedreira | 341 | 14,80 | 13,90 | 45,19 | 45,86 |
| Total | 2.642 | 13,61 | 13,20 | 45,49 | 45,76 |

A comparação usa uma passagem por versão com os mesmos gestos e simulação de 20 ms. Cada versão apresentou 2.642 quadros depois de excluir os 30 quadros de aquecimento de cada execução. As quatro trocas de cena entram no tempo da expedição. Para calcular o tempo médio do núcleo, somamos os ciclos de pose, geometria e pintura e dividimos por 320.000 e pelo número de quadros. Os FPS usam o tempo total de relógio. O painel sincronizado limita o ganho em FPS e uma passagem não mede a variação entre rodadas.

O cache da vegetação guarda amostras RGB565 com profundidade de 16 bits na mesma memória que antes guardava as arestas. Quando falta espaço, a C3D volta a guardar intervalos ou arestas. As duas áreas de trabalho agora alinham as linhas de pixels em 16 bytes. O gradiente do céu e o dither são reutilizados enquanto as cores, o horizonte, a intensidade e o tamanho permanecem iguais.

Entre os dois ZIPs, só mudou `c3d.bin`, de 278.180 para 278.020 bytes. Os modelos compactados ocupam 249.216 bytes e a reserva do app continua em 3.006 KiB. Os medidores alteram o laço em JS para reproduzir gestos e registrar tempos. No desktop, os 2.642 quadros deram imagens idênticas entre as versões, e a versão nova também coincidiu com o redesenho integral de cada quadro.

Para reproduzir, exporte cada versão do Atol e gere os três medidores abaixo. Execute cada pasta de teste separadamente na S31 e colete as linhas `ATOL_TIME`, `ATOL_DRAW` e `ATOL_LOAD`. As linhas `amostras-base` e `amostras-new` do [CSV](../../docs/atol-s31.csv) guardam os resultados. Os modos `--real` e `--combate` continuam disponíveis para a simulação em tempo real.

```sh
.venv/bin/python platforms/godot/export.py examples/atol --zip build/godot/Atol.zip
.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --combate-fixo
.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --pedreira
.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --rota-fixa
```

## Sombras, reflexos e descargas elétricas

O Atol marcou **45,95 FPS em 4.675 quadros** somando as quatro rodadas. A S31 desenhou **10.000 triângulos por quadro** do início ao fim das seis amostras, totalizando 46.750.000 triângulos e zero descartes por capacidade. Sombras, reflexos e marcadores elétricos acrescentam tempo de composição, sem incrementar a contagem de triângulos.

| Percurso na S31 | Quadros | FPS | P95 em ms | Pior em ms | Triângulos por quadro |
| --- | ---: | ---: | ---: | ---: | ---: |
| Navegação em tempo real | 603 | 45,94 | 21,57 | 43,12 | 10.000 |
| Combate em tempo real | 527 | 46,05 | 21,56 | 43,11 | 10.000 |
| Farol, oficina e embarque | 607 | 46,09 | 21,57 | 43,12 | 10.000 |
| Travessia do canal | 466 | 45,47 | 21,57 | 43,11 | 10.000 |
| Pedreira, Pulso III e embarque | 341 | 45,43 | 21,57 | 43,13 | 10.000 |
| Ciclo solar e travessia em tempo real | 2131 | 46,07 | 21,57 | 43,12 | 10.000 |

A média da expedição entre as duas ilhas foi de 45,73 FPS em 1.414 quadros. O preparo da praia levou 198,124 ms antes da partida. As quatro trocas de cena levaram 43,081, 43,123, 43,097, 43,130 ms, incluídas nas medições. A média geral é a soma dos quadros dividida pelo tempo total. Os 30 quadros de aquecimento de cada rodada ficam de fora. As linhas `sombras-*` do [CSV](../../docs/atol-s31.csv) registram os contadores da placa.

O primeiro protótipo marcou 44,39 FPS no duelo com três corsários. A C3D passou a unir as projeções das partes de cada barco antes de escurecer a água, reaproveitar o fator de perspectiva por altura de onda e restaurar a área dos indicadores que aparecem e desaparecem no HUD. O teste do canal passou de 44,43 para 45,47 FPS ao calcular os limites de tela por vértice e reaproveitá-los nas faces vizinhas. A câmera da lancha permaneceu em 44°. O código nativo, a biblioteca JS, a câmera orbital e os modelos dos quatro medidores foram comparados byte a byte com o ZIP de jogo. Os medidores usam um laço JS com reprodução de gestos e coleta dos tempos.

## Dia, noite, chuva e iluminação dinâmica

A S31 apresentou **4.671 quadros a 45,96 FPS em média**. Em cada um dos seis trechos, o mínimo e o máximo ficaram em **10.000 triângulos por quadro**. A soma foi de 46.710.000, sem descartes por capacidade. A contagem exclui o terreno fixo já guardado da praia, o HUD e os efeitos de clima em espaço de tela. O tempo medido inclui a composição desses efeitos.

| Percurso na S31 | Quadros | FPS | P95 em ms | Pior em ms | Triângulos por quadro |
| --- | ---: | ---: | ---: | ---: | ---: |
| Navegação em tempo real | 601 | 45,79 | 21,57 | 86,41 | 10.000 |
| Combate em tempo real | 524 | 45,78 | 21,57 | 43,11 | 10.000 |
| Farol, oficina e embarque | 607 | 46,09 | 21,57 | 43,12 | 10.000 |
| Travessia do canal | 466 | 45,75 | 21,57 | 43,12 | 10.000 |
| Pedreira, Pulso III e embarque | 341 | 45,82 | 21,57 | 43,13 | 10.000 |
| Ciclo solar e travessia em tempo real | 2132 | 46,09 | 21,57 | 43,12 | 10.000 |

A travessia de 46,25 s cobriu um ciclo solar inteiro. A expedição entre o Farol e a Pedreira somou 1.414 quadros a **45,91 FPS**. O preparo da praia levou 191,555 ms antes da partida. Os tempos de desembarque e embarque foram 43,090 ms, 43,120 ms, 43,095 ms e 43,131 ms, incluídos na média. A navegação registrou o maior intervalo individual, de 86,406 ms. A meta de 45 FPS foi atingida na média de todos os trechos, com quedas pontuais.

Cada uma das quatro rodadas exclui 30 quadros de aquecimento. Os medidores usam um laço JS instrumentado e os mesmos binários, biblioteca JS, câmera orbital e modelos do jogo. A média divide o total de quadros pelo tempo total. Consulte as linhas `clima-*` do [CSV](../../docs/atol-s31.csv).

A primeira versão com iluminação marcou 39,98 FPS no combate e 43,80 FPS na navegação. A C3D passou a aplicar a luz da praia na ampliação 2×, a reaproveitar trechos visíveis da vegetação e a evitar cálculos de profundidade da água em áreas sem sobreposição. A lanterna e os raios trabalham só nas faixas que atingem. Quando um texto do HUD muda, os dois buffers recebem a correção na região correspondente.

## Temporal, colisões e patrulhas

A S31 apresentou **2.524 quadros a 45,29 FPS em média**. O rasterizador recebeu e desenhou **10.000 triângulos em cada quadro**, com zero descartes por capacidade. A contagem inclui sobreposições e exclui o terreno fixo da praia armazenado em cache. Os 30 quadros de aquecimento de cada rodada ficam fora da amostra. O binário nativo, a biblioteca JS, a câmera orbital e os modelos dos três medidores foram comparados byte a byte com o pacote de jogo. Os medidores usam um laço JS instrumentado para reproduzir os gestos.

| Percurso na S31 | Quadros | FPS | P95 em ms | Pior em ms | Triângulos por quadro |
| --- | ---: | ---: | ---: | ---: | ---: |
| Navegação em tempo real | 593 | 45,18 | 21,57 | 43,30 | 10.000 |
| Combate em tempo real | 517 | 45,00 | 21,57 | 43,30 | 10.000 |
| Farol, oficina e embarque | 607 | 45,87 | 21,57 | 43,12 | 10.000 |
| Travessia do canal | 466 | 44,89 | 21,57 | 43,12 | 10.000 |
| Pedreira, Pulso III e embarque | 341 | 45,43 | 21,57 | 43,12 | 10.000 |

A média da expedição foi de **45,44 FPS** em 1.414 quadros. A travessia do canal ficou 0,11 FPS abaixo da meta. Os intervalos dos dois desembarques e embarques foram 43,094 ms, 43,119 ms, 43,099 ms e 43,125 ms, já incluídos no total. O preparo inicial da praia nessa rodada levou 158,8 ms. Os valores brutos estão nas linhas `tempestade-*` do [CSV](../../docs/atol-s31.csv). A média geral divide a soma dos quadros pela soma dos tempos.

A primeira versão com deriva contínua marcou 44,41 FPS na navegação e 41,18 FPS no combate. A C3D passou a compartilhar as bordas da malha em grupos de quatro faixas por núcleo e a concentrar os reflexos nas cristas mais altas. Com a margem de câmera de 45 cm, pequenas oscilações do barco preservam a projeção das ilhas. Os barcos, os projéteis e a água continuam em movimento.

O percurso de combate enfrenta três corsários e atravessa o temporal. Os testes de abalroamento e reboque são replays separados no Godot e na prévia nativa em computador. Eles não entram na medição física.

## Flutuação e preparação da praia

Nos **2.530 quadros** a média foi de **45,34 FPS**. Todos passaram pelo rasterizador com **10.000 triângulos** e zero descartes por capacidade. O contador inclui sobreposição de faces. O terreno guardado na memória fica fora da soma. O medidor reproduz os gestos em JavaScript e usa o mesmo binário nativo e os mesmos modelos do jogo. Os 30 quadros de aquecimento de cada rodada ficam fora da amostra.

| Percurso na S31 | Quadros | FPS | P95 em ms | Pior em ms | Triângulos por quadro |
| --- | ---: | ---: | ---: | ---: | ---: |
| Navegação em tempo real | 593 | 45,18 | 21,57 | 43,12 | 10.000 |
| Combate em tempo real | 523 | 45,70 | 21,57 | 43,11 | 10.000 |
| Farol, oficina e embarque | 607 | 45,87 | 21,57 | 43,11 | 10.000 |
| Travessia do canal | 466 | 44,70 | 21,59 | 43,12 | 10.000 |
| Pedreira, Pulso III e embarque | 341 | 45,04 | 21,57 | 43,12 | 10.000 |

A expedição fez **45,28 FPS** em 1.414 quadros. As quatro trocas de cena entram na média. O medidor registra o intervalo entre o início do quadro em que a C3D troca a cena e o início do seguinte. A taxa geral divide a soma dos quadros pela soma dos tempos. Veja as linhas `flutuacao-*` no [CSV](../../docs/atol-s31.csv).

| Transição | Intervalo em ms |
| --- | ---: |
| Desembarque no Farol | 43,10 |
| Retorno ao barco no Farol | 43,11 |
| Desembarque na Pedreira | 43,11 |
| Retorno ao barco na Pedreira | 43,12 |

A preparação antes do primeiro quadro levou 159,57 ms na navegação, 159,81 ms no combate e 160,05 ms na expedição. Esses tempos cobrem a preparação da praia e a configuração inicial da câmera, após carregar o pacote. Na versão anterior, o pior quadro do desembarque levou 172,43 ms. Uma medição separada atribuiu 82,40 ms à projeção da vegetação e 32,63 ms à montagem do terreno. A C3D agora faz esse trabalho na abertura e conserva as duas estruturas ao navegar.

## Histórico do oceano antes da flutuação

A S31 apresentou **45,31 FPS** em **2.536 quadros**, com **10.000 triângulos rasterizados em cada quadro** e zero descartes por capacidade. A média divide o total de quadros pelo tempo acumulado das três rodadas. Os 30 quadros iniciais de aquecimento de cada rodada ficam de fora. Os testes e o jogo compartilham o binário C3D e os modelos, conferidos byte a byte. O medidor reproduz os gestos em JavaScript.

| Percurso na S31 | Quadros | FPS | P95 em ms | Pior em ms | Triângulos por quadro |
| --- | ---: | ---: | ---: | ---: | ---: |
| Navegação em tempo real | 596 | 45,40 | 21,57 | 43,11 | 10.000 |
| Combate em tempo real | 526 | 45,96 | 21,57 | 86,20 | 10.000 |
| Farol, oficina e embarque | 607 | 45,64 | 21,57 | 172,43 | 10.000 |
| Travessia do canal | 466 | 44,34 | 21,63 | 43,12 | 10.000 |
| Pedreira, Pulso III e embarque | 341 | 44,92 | 21,57 | 172,43 | 10.000 |

A expedição pelo Farol, canal e Pedreira somou 1.414 quadros a **45,03 FPS**, incluindo os dois desembarques. Os picos ao trocar de cena afetam a média mesmo quando o P95 fica perto de 21,55 ms. Os tempos, ciclos e contagens estão nas rodadas `oceano-rota`, `oceano-combate` e `oceano-expedicao` do [CSV](../../docs/atol-s31.csv).

A primeira versão do oceano em 3D marcou 23,20 FPS na rota. A versão atual interpola a profundidade das ondas por faixa e atualiza no painel as áreas com mudanças de cor e objetos. A C3D calcula uma vez por face a cor dos materiais uniformes. Na praia, quando muda o número de folhas visíveis, só as áreas das faces que entram e saem precisam de uma atualização extra. As folhas de cada malha foram ordenadas pela altura projetada na tela para melhorar a leitura por faixa. O vento ficou um pouco mais suave. Os modelos ocupam 249.216 bytes com LZ4 e a reserva do aplicativo é de 3.006 KiB.

Os 10.000 incluem os atores e as faces da água ou da vegetação que passam pela rasterização. Há sobreposição e teste de profundidade. O terreno da praia armazenado em cache não entra na conta. O limite de malhas comuns segue em 5.000. O detalhamento adaptativo da água e das folhas usa o restante do orçamento.

## Histórico do mar com 5.000 triângulos

Todos os **2.417 quadros medidos** das três rodadas rasterizaram **5.000 triângulos por quadro**, sem descartes por capacidade. O contador inclui faces que se sobrepõem e exclui o terreno já armazenado na praia. As rodadas usam a mesma versão nativa, modelos e resolução do pacote jogável. O medidor em JavaScript reproduz os gestos e consulta os contadores. Os 30 quadros iniciais de aquecimento de cada rodada ficam fora da amostra.

| Percurso na S31 | Quadros | FPS | P95 em ms | Pior em ms | Triângulos por quadro |
| --- | ---: | ---: | ---: | ---: | ---: |
| Navegação em tempo real | 600 | 45,71 | 21,70 | 86,21 | 5.000 |
| Combate em tempo real | 403 | 46,05 | 21,68 | 43,12 | 5.000 |
| Farol, oficina e embarque | 607 | 45,64 | 21,69 | 129,32 | 5.000 |
| Travessia do canal | 466 | 44,90 | 21,75 | 43,36 | 5.000 |
| Pedreira, Pulso III e embarque | 341 | 45,08 | 21,72 | 129,32 | 5.000 |

A média da expedição de 1.414 quadros com os dois desembarques foi de **45,26 FPS**. A troca de cena ainda produz quadros longos. As etapas de navegação e de combate usam o delta real da placa. A expedição usa passos de 20 ms. Todas as taxas refletem o tempo de apresentação medido entre inícios de quadros. Os dados brutos estão nas rodadas `naval-rota`, `naval-duelo` e `naval-ferro` do [CSV](../../docs/atol-s31.csv).

A C3D prioriza as ilhas, os barcos, os projéteis e os demais objetos. Até 6.912 faces de ondas estão disponíveis para preencher o saldo. A câmera mantém a inclinação e a altura em relação ao mar. A C3D guarda os intervalos de cada triângulo das ondas por linha de tela e reaplica a cor e a profundidade a cada quadro. A contagem considera cada face uma vez, mesmo quando ocupa várias faixas. A superfície é plana e o movimento é lateral. Com o barco parado, a projeção das ilhas permanece válida. A pintura continua na memória de trabalho e os dois buffers do painel recebem apenas as áreas alteradas.

Na primeira versão com ondas a rota marcou 35,35 FPS. Guardar os intervalos das ondas levou a 41,67 FPS. A conversão de cores uniformes por face, o descarte antecipado de faces fora da tela e o reaproveitamento da geometria parada completaram a otimização. O bloco de modelos foi de 476.896 para 257.411 bytes com LZ4. A reserva do aplicativo é de 2.726 KiB.

## Histórico da praia antes da expansão naval

Na partida com relógio real, a coleta e a fabricação mantiveram **5.000 triângulos em cada um dos 523 quadros**. Foram 2.615.000 triângulos em 11,278 s, ou **46,37 FPS**. A captura ao final confirmou a instalação do Motor II. Incluindo os seis quadros de aproximação e entrada, a média ficou em **45,68 FPS**. A pausa mais perceptível ocorre ao desembarcar, quando a C3D prepara o fundo e a projeção das folhas.

| Percurso na S31 | Quadros | FPS | P95 em ms | Pior em ms | Triângulos por quadro |
| --- | ---: | ---: | ---: | ---: | ---: |
| Entrada no Farol, tempo real | 6 | 19,87 | 129,37 | 129,37 | 647–5.000 |
| Coleta, tempo real | 200 | 46,40 | 21,69 | 21,76 | 5.000 |
| Oficina e motor, tempo real | 323 | 46,36 | 21,70 | 27,49 | 5.000 |
| Navegação, tempo real | 599 | 45,63 | 21,69 | 86,22 | 156–660 |
| Farol, oficina e embarque | 607 | 45,72 | 21,69 | 129,33 | 667–5.000 |
| Canal | 466 | 45,00 | 21,75 | 43,24 | 181–696 |
| Pedreira, Pulso III e embarque | 341 | 45,19 | 21,70 | 129,39 | 356–5.000 |

A expedição com os dois desembarques, nas três últimas linhas, fez **45,35 FPS** em 1.414 quadros e 31,179 s. Todas as rodadas terminaram sem descartes por capacidade. O [CSV](../../docs/atol-s31.csv) identifica os testes como `brisa`, `navegar` e `travessia`. As médias usam o total de quadros dividido pelo tempo medido. Os 30 quadros iniciais de aquecimento ficam fora da medição.

A contagem é feita após a seleção de detalhe e o recorte, antes da oclusão por profundidade. Um triângulo pode ficar atrás de outro. Cada folha usa arestas e plano de profundidade pré-projetados. As faces da vegetação com cobertura passam pelo rasterizador a cada quadro, e cada face é contada uma vez mesmo quando atravessa várias faixas. A quantidade de capim se adapta ao orçamento que sobra depois dos atores. Só os blocos que mudaram precisam ser transferidos ao painel. A camada fixa com cor e profundidade fica fora da contagem. Na reprodução em desktop, os 940 quadros a pé ficaram em 5.000, com pico de 8.375 faces disponíveis nas malhas visíveis antes da seleção. A comparação com a pintura integral a cada 11 quadros passou.

O bloco de modelos passou de 489.876 para 218.367 bytes com LZ4. A reserva do aplicativo é de 2.701 KiB. O código nativo e os modelos das três cópias de teste foram comparados byte a byte com a versão instalada.

## Histórico da expedição antes da vegetação animada

| Percurso na S31 | Quadros | FPS | P95 em ms | Pior em ms | Triângulos rasterizados por quadro |
| --- | ---: | ---: | ---: | ---: | ---: |
| Navegação em tempo real | 603 | 45,94 | 21,69 | 43,27 | 159–662 |
| Farol, oficina e motor | 607 | 46,02 | 21,67 | 64,67 | 254–690 |
| Travessia até a Pedreira | 466 | 45,27 | 21,75 | 43,24 | 181–696 |
| Mineração, Pulso III e embarque | 341 | 45,71 | 21,66 | 64,78 | 282–405 |
| Porto | 180 | 45,14 | 21,73 | 86,22 | 596–668 |
| Primeiros três cristais | 656 | 46,09 | 21,68 | 43,13 | 161–605 |
| Oeste e retorno | 1649 | 46,20 | 21,69 | 43,27 | 108–582 |
| Grade fixa, rodada 1 | 360 | 46,39 | 21,69 | 22,09 | 5.000 |
| Grade em órbita, rodada 1 | 181 | 45,73 | 21,71 | 43,13 | 5.000 |
| Grade fixa, rodada 2 | 360 | 46,39 | 21,66 | 21,96 | 5.000 |
| Grade em órbita, rodada 2 | 181 | 46,51 | 21,64 | 21,78 | 5.000 |

A expedição completa fez **45,70 FPS** em 1.414 quadros. O teste com os cinco cristais, incluindo 180 quadros no porto, fez **46,09 FPS** em 2.485 quadros. Nenhum quadro excedeu a capacidade dos lotes. A taxa de cada percurso é a soma de quadros dividida pelo tempo total. O contador de triângulos é posterior ao recorte e à seleção geométrica. No cenário fixo da praia a geometria de fundo já está em uma camada com profundidade. No mar, os 81 setores têm 16.928 triângulos no total, com teto simultâneo calculado de 4.892. O percurso de fabricação chegou a selecionar 4.470. Naquela versão só a grade separada rasterizava 5.000 faces por quadro.

A versão anterior da expedição fez 25,82 FPS em 1.414 quadros. Na travessia entre os dois desembarques, a pintura consumia 41,45 ms por quadro. Esse custo caiu para 7,70 ms. A nova versão usa o fundo do WorldEnvironment para o azul do mar, mantém as ondulações em 3D e constrói anéis contíguos ao redor das ilhas. Desapareceu a variação de azul entre as grandes faces do oceano. A pintura em faixas de quatro linhas cabe na SRAM. Blocos sob painéis opacos ficam protegidos e cada buffer conserva a posição anterior dos marcadores. Para validar isso, o teste de desktop compara pixels com uma pintura integral da mesma pose a cada 11 quadros.

A grade ocupa 300 × 300 pixels do painel, sem textura e com pouca sobreposição. Nas duas medições finais, as 5.000 faces foram pintadas em todos os 1.082 quadros. Com a câmera parada, o exportador permite reutilizar a projeção de cenas inteiramente estáticas. Para medir também a geometria, a segunda fase inicia um arraste e alterna entre dois ângulos próximos. As mudanças forçam nova projeção. O tempo médio de geometria nessa fase caiu de 14,61 ms para cerca de 8,5 ms. Materiais sem iluminação, textura ou cores de vértice podem guardar apenas a cor constante e os gradientes de profundidade. O custo depende também da área coberta e dos materiais.

Nos [dados brutos](../../docs/atol-s31.csv), `expedicao` é a referência anterior. `fastfoundry`, `voltafps` e `realfps` são a primeira passagem otimizada. `expfinal`, `voltafinal` e `realfinal` usam o binário daquela versão do Atol. `gradefps`, `gradeproj` e `gradeflat` são etapas intermediárias. `gradecolor` e `gradeconfirm` são as duas repetições finais da grade.

## Histórico das versões anteriores


| Cenário | Quadros | FPS | P95 em ms | Triângulos rasterizados por quadro |
| --- | ---: | ---: | ---: | ---: |
| Grade, duas rodadas | 2 × 360 | 23,20 / 23,20 | 44,01 / 44,01 | 5.000 |
| Original no porto | 2 × 180 | 15,47 / 15,47 | 65,99 / 66,00 | 492–496 |
| Original em movimento | 2 × 656 | 16,01 / 16,08 | 65,03 / 65,83 | 183–506 |
| Ampliado no porto | 180 | 15,47 | 65,21 | 492–561 |
| Ampliado no mesmo trajeto | 656 | 15,73 | 66,00 | 183–506 |
| Ampliado no oeste e retorno | 1.649 | 16,09 | 65,07 | 121–529 |
| Tempo real em 512 × 300 | 207 | 15,72 | 65,11 | 180–498 |
| Tempo real em 256 × 150 | 305 | 23,20 | 44,01 | 159–479 |

Reduzir a resolução interna para 256 × 150 aumentou a taxa de quadros em 48%. Os dois ensaios em tempo real terminaram no terceiro cristal com dois escudos. A geometria custou 3,52 e 3,42 ms por quadro, respectivamente. Já o tempo de pintura e composição caiu de 40,05 para 26,15 ms. A água, as ilhas e o barco perdem detalhe nessa configuração. O radar e o texto continuam na resolução do painel.

Adicionamos dois cristais, duas minas com patrulha e perseguição, escudos, radar e uma missão de retorno. Na rota comum, o tempo médio por quadro passou de 62,32 ms para 63,59 ms, aumento de cerca de 2%. O radar em movimento invalida o quadro inteiro nessa versão. As flags comuns passaram de 7 para 15. Há apenas uma passagem longa da versão ampliada, então essa diferença é indicativa. Nenhum quadro medido excedeu a capacidade dos lotes.

Os [dados de cada rodada](../../docs/atol-s31.csv) incluem tempos em microssegundos, descartes por capacidade, flags e ciclos acumulados. Os FPS correspondem a quadros produzidos por segundo de relógio da placa. O P95 é o tempo dentro do qual terminaram 95% dos quadros.

### Metodologia das medições históricas

- A grade usa quatro planos coplanares de 1.250 triângulos, todos de frente para a câmera e sem textura. O quinto fica fora do alcance. O quadrado vermelho ocupa 300 × 300 pixels no painel. O contador após o descarte geométrico ficou em 5.000 em todos os 720 quadros das duas rodadas. Não há sobreposição pesada entre os planos.
- O mar ocupa a tela inteira. Na rota original, a preparação da geometria levou cerca de 3,4 ms por quadro e a pintura com composição do HUD levou 38,5 a 38,8 ms. Na grade, essas etapas levaram 13,4 a 13,5 ms e 10,1 a 10,4 ms. Cada valor vem da diferença dos contadores de ciclos de uma etapa em `core_frame`, dividida por 320 mil e pelo número de quadros. O intervalo total inclui também a simulação, JS, instrumentação, apresentação e espera.
- A comparação usa o mesmo gesto sintético com passo de simulação de 20 ms. Foram descartados 30 quadros iniciais. O barco passa 180 quadros no porto e percorre em 656 quadros os três cristais originais. A versão ampliada continua por 1.649 quadros até o oeste e de volta ao porto. As minas continuam se movendo durante a espera. O passo fixo permite repetir cada quadro, mesmo que a placa leve mais de 20 ms para produzi-lo.
- Nos ensaios em tempo real, o jogo usa o seu delta normal e recebe comandos de direção ao longo de 13,12 segundos. A troca de direção só ocorre no início de um quadro, então a posição final pode variar. Esses ensaios não medem a latência do sensor de toque.

## Como repetir

Gere o [ZIP do jogo](README.md#exportar-e-testar). A partir da raiz do repositório, prepare cópias de bancada separadas. O binário nativo e os modelos do jogo são idênticos aos da versão jogável. A instrumentação em JS faz as leituras extras a cada quadro e só imprime os resultados após a última medição.

```sh
.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --ciclo
.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --combate
.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --praia-real
.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --grade --volta
.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --real
.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --pedreira
```

Para o ciclo inteiro, use `celerctl apps install --run build/atol-s31/AtolCiclo` e aguarde 51 s antes de coletar o registro.

Para o duelo, use `celerctl apps install --run build/atol-s31/AtolNaval` e aguarde 17 s. Colete o registro antes de trocar de aplicativo. O percurso sai do porto, recebe a primeira salva e dispara até afundar os três corsários.

Para a praia, use `celerctl apps install --run build/atol-s31/AtolBrisa` e aguarde 16 s. A opção `--praia-real` preserva a origem e a soltura de cada gesto, usando o delta do jogo. Para a versão determinística, gere a mesma pasta com `--praia`. Ambas isolam a troca de cena nos seis primeiros quadros após o aquecimento.

Use `celerctl apps install --run build/atol-s31/AtolPlusBench` e aguarde cerca de 60 s. Colete `celerctl logcat --dump --grep 'ATOL_(LOAD|TIME|DRAW)'` após o término. A saída se repete por um minuto para facilitar a coleta. Guarde apenas um par de linhas por fase do aplicativo em execução. Faça o mesmo com `GradeBench` e `AtolRealBench` em rodadas separadas, aguardando cerca de 20 s em cada uma. Para o percurso de 1.414 quadros, rode `AtolIlhaBench` e aguarde 35 s. Com `--ilha` o percurso termina após a instalação do motor. A opção histórica `--real4` em 256 × 150 serve apenas para pacotes antigos sem o adaptador de clima. A versão atual usa `--real` em 512 × 300. Sem opções, o gerador produz `AtolBench` para repetir apenas o porto e a rota curta.

`ATOL_LOAD` traz a preparação inicial em microssegundos e os pares de cena de destino e duração da troca. A praia é 1 e o mar é 0. `ATOL_TIME` registra fase, quadros, tempo total, P50, P95, P99 e pior intervalo. `ATOL_DRAW` registra fase, mínimo, máximo e soma dos triângulos, descartes, flags comuns a todos os quadros e ciclos de pose, geometria e pintura. As capturas de tela foram feitas após a coleta.
