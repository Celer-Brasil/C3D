# Platformer 3D com as 73 moedas

Archipel é um teste do [Platformer 3D do Godot](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/platformer), sob licença MIT. O [gerador](../tests/godot_archipel.py) confere os arquivos pela identificação Git e produz uma cena editável. Mantém as 2.921 células da grade, os quatro inimigos, o jogador e as 73 moedas nas posições de origem. Os scripts do jogo continuam em GDScript no projeto e são compilados para C++ e RISC-V no aplicativo da S31.

## Projeto original

Para testar o jogo completo, use a opção abaixo com as [ferramentas APP1](godot-native-app.md), a biblioteca meshoptimizer e os templates do Godot.

```sh
.venv/bin/python tests/godot_archipel.py --original --all build/platformer
```

O [manifesto](../tests/fixtures/platformer_full/files.json) fixa a revisão de 143 arquivos do projeto e da licença MIT. A cópia inclui todas as cenas e scripts, sem as duas entradas de divulgação da pasta `screenshots`. O teste acrescenta apenas `c3d.export.json` à raiz do jogo. Para usar um checkout local da mesma revisão, acrescente `--local /caminho/para/godot-demo-projects`.

O diretório de saída contém o projeto editável, as versões Linux, Windows e Android de depuração, o relatório `platformer.json`, capturas e o aplicativo da S31. Para testar na placa, descompacte `platformer.zip` e instale a pasta completa `NPlatformer3D` no microSD. Os arquivos de áudio e geometria acompanham o módulo nativo.

O APP1 inicia com 626 nós. Os oito scripts geram 29 funções nativas. Cada projétil usa seis nós. A reserva automática de 650 nós permite manter três projéteis e criar o quarto até a remoção adiada do mais antigo. O perfil preserva os 120 Hz e o teto de oito passos por quadro do projeto. O orçamento de envio e a capacidade do rasterizador são de 12.000 triângulos. O pacote com cubemaps precisou de 5.004.608 bytes contíguos, ou 5.008.704 com telemetria. Esses limites não indicam uma taxa de quadros na placa.

No PC, o teste com sanitizadores compara as poses de duas moedas, os 73 eventos de coleta, as emissões, o contador, a visibilidade e sete amostras da animação do projétil com o Godot. A sequência posiciona o jogador nas moedas para provocar colisões. Uma segunda sequência usa o joystick e os botões para avançar, saltar, disparar quatro vezes e voltar à posição inicial. O teste confirma a leitura de `assets.bin` durante a abertura e nenhuma leitura adicional desse arquivo durante o percurso.

O brilho das 73 moedas usa uma única textura de 16 × 16. A placa de texto do cenário testa a profundidade e desaparece com a distância. A sombra do jogador usa o gradiente de origem. O céu usa seis faces de 64 × 64 e as sete sondas de reflexão usam 16 × 16 por face. A exportação grava 69 KiB de dados RGB565 comprimidos em aproximadamente 12 KiB no SD. O teste compara os centros das seis faces com a câmera do Godot 4.8 em OpenGL, com tolerância de 22 níveis por canal para a conversão de cor. Com tempo e câmera fixos, substituir as sete sondas pelo reflexo do céu alterou 2.352 pixels. Ao reativar as sondas, a imagem coincidiu byte a byte com a inicial.

### Medição do projeto original na S31

O perfil com telemetria abriu do microSD no CelerOS 1.22.0 com heap Duktape do aplicativo em zero. O botão de disparo elevou a contagem de 626 para 632 nós. Após deslocamento pelo controle de toque, a contagem voltou a 626. O áudio registrou uma interrupção em 495.901 amostras.

| Vista | FPS | Triângulos enviados | Desenho 3D | Passos de física/s |
|---|---:|---:|---:|---:|
| Inicial, três janelas | 11,24 a 11,25 | 5.114 | 34,4 a 34,5 ms | 90 |
| Após deslocamento, uma janela | 6,62 | 9.478 | 54,9 ms | 53 |

Não houve descarte por capacidade nessas janelas de aproximadamente três segundos. As duas vistas têm cargas diferentes. Para 46,2 FPS, o quadro inteiro teria de caber em 21,65 ms. A comparação das 73 coletas continua sendo feita no PC.

O APK com o mesmo projeto abriu em Vulkan Mobile no emulador Android 36.1 e respondeu ao controle de movimento. O executável Windows foi exportado e identificado como PE32+ x86-64. A execução no Windows continua pendente.

O encerramento automático após 120 quadros no Linux deixou quatro reproduções de `enemy/robot_walk.wav` ativas. O mesmo aviso ocorreu ao executar o projeto de origem no Godot 4.8. A comparação de referência silencia os sons no processo de teste. Os arquivos exportados mantêm o áudio.

## Reprodução da versão reduzida

Com as [ferramentas APP1](godot-native-app.md), a biblioteca meshoptimizer e os templates do Godot instalados, execute na raiz do repositório.

```sh
.venv/bin/python tests/godot_archipel.py --all build/archipel/export
```

O teste gera o projeto Godot editável, o executável Linux, o executável Windows, o APK de depuração, o ZIP da S31, capturas da simulação nativa e um JSON com a sequência de coleta e a soma SHA-256 de main.clrn. Para evitar novos downloads, use `--local /caminho/godot-demo-projects` com os arquivos da revisão indicada. Sem `--all`, o teste usa uma pasta temporária. A opção `--checkpoint` também exporta Lookout, com o jogador na primeira moeda para facilitar o teste de toque na placa. Não altera o script nem a posição dos inimigos.

Para jogar, avance com a seta para cima, salte com a seta amarela e dispare com a mira. O controle com duas setas combina salto e avanço. O botão no canto superior direito repõe a posição inicial.

## Versão com joystick da cena original

Para combinar os quatro inimigos, 73 moedas, 73 emissores, rótulos 3D e o [joystick de Pilot](godot-platformer.md), use o perfil abaixo. O diagnóstico é um pacote separado que encerra automaticamente depois de 64 quadros.

```sh
.venv/bin/python tests/godot_archipel.py --touch-ui --sd-assets --all build/archipel/toque \
  --s31-replay build/archipel/diagnostico.zip
```

O projeto usa o [modo compacto](godot-native-app.md#modo-compacto-para-3d), 564 posições para nós e 1.360 KiB para o Bullet. Os sete scripts geram 27 funções nativas. Com 540 nós iniciais, o replay C++ testou a caminhada, o salto, quatro disparos e a recarga da cena com uma ação ativa. A contagem atingiu 564 nós durante a reciclagem dos projéteis. O teste do botão de retorno confere a posição do jogador diretamente. A câmera segue o personagem de forma independente e pode terminar em outro ângulo. O teste de coleta em PC conferiu a sequência das 73 moedas e das rajadas com o Godot. Ele reposiciona o personagem para isolar cada contato.

Em uma medição anterior na Guition S31 com CelerOS 1.22.0, API 70, o módulo jogável com [filtragem em duas faixas](godot-ui.md#ajustar-imagens-com-texturerect) ocupa 517.372 bytes. A imagem com BSS exige 4.185.728 bytes contíguos, com 8.576 bytes de folga no limite de 4 MiB. O heap Duktape do aplicativo ficou em zero. O joystick, o tiro e o salto responderam aos toques enviados por `celerctl`. O número de corpos rígidos passou de quatro para cinco durante o disparo. A câmera acompanhou o deslocamento vertical do salto.

| Janela na placa | FPS | Passos de física/s | Desenho 3D, ms/quadro | Interface e efeitos, ms/quadro |
| --- | ---: | ---: | ---: | ---: |
| Repouso A | 4,97 | 79,62 | 21,01 | 23,49 |
| Repouso B | 5,00 | 80,15 | 20,96 | 23,46 |
| Avanço, tiro e salto | 4,25 | 68,01 | 35,51 | 26,01 |

A coluna de interface inclui o rótulo 3D e as partículas. As janelas são curtas. O passo fixo é de 120 Hz e o limite de 16 passos por quadro faz o jogo avançar mais devagar que o tempo real nessas condições.

### Divisão espacial do GridMap

O [índice de colisões](../platforms/godot/dynamics/grid_tree.h) agrupa as 1.058 formas do terreno segundo o espaço que ocupam. Antes, dividia cada grupo ao meio. O novo corte reduz a sobreposição das caixas sem mudar a ordem das folhas. A reconstrução reutiliza as caixas dos ramos para calcular os cortes e continua usando 8.464 bytes temporários na S31. No PC, a contagem de pares de caixas examinados em 64 quadros caiu de 1.172.663 para 779.207. As chamadas de colisão entre as formas individuais permaneceram em 14.625.

Na Guition S31, executamos os mesmos 1.024 passos de física em 64 quadros, na ordem nova, anterior, anterior, nova. Os oito pontos de controle de cada percurso coincidiram em estado da simulação, imagem RGB565 e contagem das linhas de contato. A tabela mostra a mediana das médias em ms por quadro. As colisões fazem parte do passo do Bullet e os sensores fazem parte da sincronização.

| Etapa | Corte ao meio | Corte espacial | Variação |
| --- | ---: | ---: | ---: |
| Colisões | 44,379 | 41,467 | −6,56% |
| Passo do Bullet | 57,679 | 54,669 | −5,22% |
| Sensores | 24,648 | 22,070 | −10,46% |
| Sincronização | 43,249 | 40,343 | −6,72% |
| Quadro completo | 212,130 | 204,270 | −3,71% |

### Projétil original

Com `--touch-ui --sd-assets`, o gerador conserva `player/bullet/bullet.tscn` byte a byte e confere o arquivo contra o conteúdo da revisão de origem. A cena inclui duas esferas, a forma de colisão, um emissor contínuo, uma luz e todas as trilhas de `life`. A C3D reduz a geometria durante a exportação para a placa. A [implementação dos efeitos](godot-native-app.md#efeitos-de-projéteis) usa três conjuntos independentes de luz e rastro, um por instância simultânea.

O teste do PC compara a escala, o alcance e a visibilidade em sete instantes entre 0 e 1,75 s. A esfera some aos 1,5 s. A luz ainda alcança 0,625 m nesse instante. As partículas antigas terminam de desaparecer depois que a emissão para. Na captura com três projéteis, havia 37 partículas. Com a cena parada, desligar os rastros mudou 1.848 pixels RGB565. Desligar também as luzes mudou mais 25.283 pixels em relação à captura sem os rastros. Essas diferenças medem a contribuição de cada efeito no rasterizador nativo.

O primeiro diagnóstico exigia 4.069.696 bytes contíguos e não abriu quando o maior bloco livre era de 3.997.696 bytes. O novo índice de propriedades do modo compacto economizou 106.800 bytes de BSS, mantendo as doze capturas do PC idênticas. O aplicativo jogável ocupa 450.508 bytes em `main.clrn` e 93.171 bytes em `assets.bin`. Exige 3.961.344 bytes contíguos. No replay nativo do PC, os seis acessos aos recursos ocorreram durante a abertura.

Na Guition S31, o teste comparou o projétil simplificado (A) com o original (B), ambos com o índice compacto, na ordem B, A, A, B. Cada percurso teve 64 quadros e 1.024 passos de física. Nos oito pontos de controle, os resumos dos corpos e as contagens de linhas de contato coincidiram entre as quatro execuções. Os resumos RGB565 coincidiram entre repetições da mesma versão. A geometria do projétil também muda a distribuição do orçamento de triângulos entre as outras malhas, por isso as imagens já diferem antes do primeiro disparo.

| Tempo em ms por quadro | A simplificado | B original |
| --- | ---: | ---: |
| Passo do Bullet | 58,260 | 57,449 |
| Sincronização e sensores | 36,072 | 37,008 |
| Interface e efeitos | 21,181 | 22,085 |
| Quadro completo | 200,551 | 209,936 |

A versão com o projétil original aumentou em 4,68% o tempo do quadro completo. A medição inclui a redistribuição dos triângulos entre as malhas.

O aplicativo jogável iniciou em `/sd/apps/NArchipel` com heap Duktape do aplicativo igual a zero. Na janela de movimento, registrou 4,13 FPS e 66,09 passos de física por segundo. As três janelas seguintes ficaram entre 4,18 e 4,21 FPS. O registro dessa sessão mostrou quatro corpos rígidos e a captura não mostrou o projétil em voo. A verificação visual dos três disparos simultâneos foi feita no replay C++ no PC. Após fechar o jogo, a leitura dos cinco arquivos do SD coincidiu byte a byte com o ZIP de instalação.

Para repetir a comparação em uma pasta com os quatro registros, use o comando abaixo. Sem `--visual-change`, o comparador exige igualdade de RGB565 inclusive entre versões.

```sh
.venv/bin/python tests/godot_archipel_profile.py --visual-change --before a1.log a2.log --after b1.log b2.log
```

### Ações curtas e seleção dos nós ativos

O módulo passou a registrar [as transições de cada ação](godot-ui.md#ações-entre-quadros-e-passos-de-física) separadamente para o quadro e para o próximo passo de física. No replay nativo, a pressão e a soltura em dois quadros sem avanço do relógio aparecem juntas no passo seguinte. O teste cobre o botão de salto da cena e o comando adicional de salto com avanço.

Em cenas 3D, dois conjuntos de bits identificam os nós que precisam de atualização no quadro e no passo físico. A ordem continua crescente por índice. Depois de chamar um script, o iterador relê a palavra atual para encontrar animações iniciadas durante a própria passagem. O limite superior continua sendo o último nó existente no início da passagem. Os integradores dos corpos usam a tabela de métodos do script diretamente.

Na S31, A usava o projétil original e percorria todos os nós. B inclui as transições de ação e a seleção por bits. O teste usou a ordem A, B, B, A, com 1.024 passos por percurso. Os resumos físicos, as linhas de contato e o RGB565 coincidiram nos oito pontos de controle dos quatro percursos. No computador, as doze capturas RGB565 da cena também coincidiram byte a byte. O módulo jogável B ocupa 450.780 bytes e precisa de 3.961.216 bytes contíguos.

| Medição interna em ms por quadro | A | B |
| --- | ---: | ---: |
| Passo do Bullet | 57,428 | 57,537 |
| Sincronização e sensores | 36,999 | 35,799 |
| Interface e efeitos | 22,174 | 22,064 |
| Quadro completo | 209,909 | 207,915 |

A redução observada foi de 0,95% com as duas mudanças juntas. As duas execuções de B registraram seis partículas no quadro 18, 22 em dois emissores no quadro 23 e seis no quadro 41. Para validar essas amostras, preserve as linhas `SHOT` e `ISLAND` de cada execução em um registro separado.

```sh
.venv/bin/python tests/godot_archipel_profile.py --require-shots --before a1.log a2.log --after b1.log b2.log
```

### Captura de disparos na placa

O diagnóstico de captura executa a caminhada, o salto e quatro disparos pelos controles da tela. Ao final de 290 passos físicos, ele mantém o quadro com três projéteis por 25 segundos para permitir uma captura pelo CelerOS. O relógio do sistema continua avançando. Os dois diagnósticos usam o nome `NIslandTest` e devem ser instalados um de cada vez. O pacote jogável continua em `NArchipel`.

```sh
.venv/bin/python tests/godot_archipel.py --touch-ui --sd-assets --all build/archipel/toque \
  --s31-replay build/archipel/medicao.zip --s31-capture build/archipel/disparos.zip
```

Na S31, o último quadro registrou 564 nós, sete corpos rígidos, três emissores e 37 partículas. A captura mostrou o rastro acima do jogador. Entre a prévia C++ do PC e a placa, 136 dos 614.400 pixels diferiram em RGB565. A comparação descarta os bits extras criados ao expandir as cores para PNG. Ela mede a consistência do rasterizador nativo entre as duas plataformas. O renderizador do Godot tem iluminação e geometria próprias.

Para conferir as imagens incluídas nas medições, acrescente `--frames disparo-pc.png disparo-s31.png` ao comando de comparação dos registros. A contagem de pixels é informativa. O teste de repetibilidade do percurso na S31 continua exigindo igualdade dos resumos de imagem.

### Instalação no microSD

O pacote jogável fica em `/sd/apps/NArchipel`. Na primeira versão com os recursos embutidos, o CelerOS carregou o módulo de 523.020 bytes sem criar um heap Duktape para o aplicativo. O arquivo deixa 1.268 bytes livres no limite de 512 KiB. A imagem e a BSS precisam de um bloco contíguo de PSRAM durante a execução. Mesmo com mais de 7 MB livres no launcher, o maior bloco na placa era de 4.128.768 bytes. Com 1.432 KiB para o Bullet, a versão de diagnóstico tentou reservar 4.188.992 bytes e falhou. Reduzimos a reserva em 72 KiB em ambos os pacotes. A versão jogável passou a exigir 4.117.056 bytes com o alinhamento do carregador. A folga de 11.712 bytes varia com o uso da placa.

### Malhas, animação e interface fora do módulo

Para usar o [carregamento de recursos 3D pelo cartão](godot-native-app.md#recursos-3d-no-microsd), execute o teste com o firmware de bancada que inclui `CELER_APP_ASSETS_V1`.

```sh
.venv/bin/python tests/godot_archipel.py --touch-ui --sd-assets --all build/archipel/cartao \
    --s31-replay build/archipel/medicao.zip
```

Na medição anterior, com o projétil simplificado, o arquivo `assets.bin` somava 88.177 bytes. Incluía 45.090 de geometria e texturas, 4.712 do atlas de interface, 10.855 de animação, 844 dos vértices de colisão, 8.144 da tabela de colisores e 18.532 de máscaras. No replay em PC, as seis leituras ocorreram ao iniciar a cena e nenhuma durante as 73 coletas. As onze imagens RGB565 coincidiram com a referência anterior. Uma versão antiga do firmware recebe o erro 101 antes da criação da cena. A prévia recusa o arquivo ausente, truncado ou com um byte alterado.

Na S31, com a mesma revisão de física nas duas versões do diagnóstico, fizemos três percursos completos de 64 quadros e 1.024 passos. As contagens de contato e os resumos acumulados do estado e dos pixels coincidiram nos oito pontos. A segunda tentativa com o módulo embutido falhou antes do primeiro quadro. O maior bloco da PSRAM era de 4.063.232 bytes. Na sequência o diagnóstico com recursos externos completou o percurso. A tabela exclui a tentativa sem quadros e informa o tempo do primeiro tick separadamente.

| Diagnóstico em ordem de execução | Módulo em bytes | Bloco contíguo em bytes | Primeiro tick em ms | Média em ms/quadro |
| --- | ---: | ---: | ---: | ---: |
| Recursos externos A | 437.268 | 4.031.168 | 626,731 | 213,052 |
| Recursos embutidos | 521.732 | 4.115.648 | 463,926 | 211,696 |
| Recursos externos B | 437.268 | 4.031.168 | 627,201 | 214,881 |

A leitura no cartão aumentou o tempo de abertura. Com apenas uma passagem completa do controle, o ensaio não demonstra ganho de FPS. O pacote jogável exportado depois com o Bullet atualizado usa um módulo de 442.012 bytes e exige um bloco de 4.036.096 bytes. O jogo abriu com 540 nós, sem heap Duktape de aplicativo. A S31 registrou 4,91 a 5,03 FPS no início e 3,86 FPS com a câmera voltada para outra parte do nível. O joystick, o salto e o tiro responderam aos toques. A separação das peças do personagem durante o movimento continua visível.

### Alcance da câmera e detalhes do personagem

Na versão seguinte, o exportador reservou 475 triângulos adicionais para o robô. A malha passou de 385 para 860 triângulos. Em cenas com GridMap grande, a C3D testa uma redução com tolerância de 1% para os esqueletos de `CharacterBody3D`. Ela usa essa versão se ainda couber terreno com alcance mínimo de 4 metros nos dois lotes. O material metálico do robô recebe uma aproximação difusa, sem reflexos. A animação ainda usa o osso dominante por vértice.

O alcance mínimo é uma garantia para a geometria próxima. A cada quadro, a C3D descarta setores fora da câmera e usa o espaço restante nos dois núcleos para desenhar os setores seguintes em ordem de distância à superfície da esfera envolvente. Os inimigos entram no orçamento com o setor mais próximo. Os limites continuam em 64 objetos e 2.500 triângulos de entrada por núcleo. Quando acabam os mapeamentos de textura, uma amostra do nível de menor resolução preserva a cor da face. Ainda pode haver cortes na paisagem distante. A seleção automática se aplica ao GridMap grande de APP1 e mantém as distâncias de visibilidade definidas pelo autor em outras cenas.

Na Guition S31, com recursos no microSD, rodamos quatro percursos na ordem anterior, nova, nova, anterior. Cada um teve 64 quadros e 1.024 passos do Bullet. Os oito resumos do estado físico e as contagens de linhas de contato coincidiram entre versões. Os pixels mudaram nos oito pontos e se repetiram exatamente nas duas passagens de cada versão.

| Média em ms por quadro | Anterior | Nova |
| --- | ---: | ---: |
| Passo do Bullet | 59,567 | 59,753 |
| Sincronização e sensores | 43,143 | 44,145 |
| Interface e efeitos | 28,060 | 28,567 |
| Restante, incluindo desenho 3D | 85,537 | 96,715 |
| Quadro completo | 216,308 | 229,180 |

O quadro custou 5,95% a mais. No jogo interativo a S31 registrou de 3,64 a 4,70 FPS nas janelas observadas. O pacote usa 443.244 bytes em `main.clrn`, 92.781 em `assets.bin` e 4.046.976 bytes contíguos para imagem e BSS. A abertura registrou 540 nós, primeiro tick em 671,276 ms e heap Duktape do aplicativo igual a zero. As seis leituras no replay do PC ocorreram na abertura. A verificação visual do percurso cobre a plataforma sob as moedas, a cabeça do robô, as faces distantes no salto e o inimigo à esquerda.

### Sensores de piso e parede dos inimigos

Os quatro inimigos usam dois nós `RayCast3D` cada. O controlador consulta `is_colliding()` durante a integração. Com os quatro ativos e 16 passos por quadro, são 128 testes. O compilador conserva a frequência de atualização dos sensores. Ele separa esse caso das [consultas que precisam do contato mais próximo](godot-native-app.md#consultas-de-raio-no-espaço-3d).

No caminho booleano, o Bullet pode parar no primeiro contato aceito. Para uma caixa estática do GridMap, a C3D guarda os índices do corpo e da forma. A próxima consulta reaplica os filtros e testa o novo segmento na caixa atual, incluindo as divisões internas. Se essa tentativa falhar, o Bullet pesquisa a cena. As consultas que começam dentro das formas com `hit_from_inside` continuam no caminho completo. Na árvore de nós, o cálculo dos extremos usa diretamente os vetores e pula rotações nulas.

Na Guition S31 com CelerOS 1.22.0, API 70, a sequência A, B, B, A comparou a versão da seção seguinte com essa mudança. Cada percurso teve 1.024 passos em 64 quadros. Os resumos de estado e RGB565 e as contagens de linhas de contato coincidiram em todos os oito pontos de controle. As onze imagens do teste nativo no PC coincidiram byte a byte.

| Tempo em ms por quadro | A anterior | B atual | Variação |
| --- | ---: | ---: | ---: |
| Sensores | 22,154 | 18,548 | −16,28% |
| Sincronização incluindo sensores | 41,549 | 37,668 | −9,34% |
| Passo do Bullet | 58,564 | 60,825 | +3,86% |
| Interface e efeitos | 24,140 | 21,752 | −9,89% |
| Quadro completo | 211,850 | 207,938 | −1,85% |

O ganho do quadro foi menor que o dos sensores. A instrumentação também registrou diferenças em etapas que usam o mesmo algoritmo nos dois módulos, incluindo a interface. A tabela mede os binários completos e não isola o efeito de cada mudança no código.

O jogo no microSD usa 443.084 bytes em `main.clrn`, 92.781 bytes em `assets.bin` e um bloco contíguo de 4.047.872 bytes. O aplicativo abriu com 540 nós, sem heap Duktape. Na janela de 12 quadros com toque, a placa apresentou 3,97 FPS e executou 63,63 passos de física por segundo. O jogo ainda fica abaixo dos 120 passos por segundo configurados na cena.

### Consultas imediatas da câmera e custo do contador

O compilador reconheceu as três [consultas de raio](godot-native-app.md#consultas-de-raio-no-espaço-3d) do script de câmera original. A cada passo, o código nativo evita criar três objetos de parâmetros e copiar três listas de exclusões. O resultado de cada consulta conserva os sete campos quando há contato. Os cinco textos do contador usam [interpolação por linhas e colunas](godot-ui.md#contador-visível-ao-girar-a-câmera).

A Guition S31 executou os dois módulos a partir do mesmo arquivo de recursos no microSD, na ordem A, B, B, A. Cada percurso durou 64 quadros com 1.024 passos de física. Nos oito pontos de controle, os resumos acumulados de estado e RGB565 e as contagens de linhas de contato coincidiram entre as quatro execuções. No PC, as onze capturas RGB565 também foram idênticas byte por byte. Os valores abaixo são as médias dos dois percursos de cada versão em ms por quadro.

| Etapa | A anterior | B otimizada | Variação |
| --- | ---: | ---: | ---: |
| Passo do Bullet | 59,634 | 58,614 | −1,71% |
| Sincronização e sensores | 44,189 | 41,602 | −5,86% |
| Interface e efeitos | 28,696 | 24,161 | −15,80% |
| Quadro completo | 229,271 | 211,942 | −7,56% |

Em dois percursos adicionais com cronômetros internos, um por versão, a coleta de memória passou de 9,451 para 2,391 ms por quadro e o texto 3D passou de 11,261 para 7,330 ms. Os controles filtrados ficaram em 5,789 e 5,731 ms. Os cronômetros alteram o binário, por isso a tabela usa os percursos sem essa instrumentação extra.

Para conferir os quatro registros de referência, execute o comparador no diretório da C3D após extrair o pacote de medições.

```sh
.venv/bin/python tests/godot_archipel_profile.py --before a1.log a2.log --after b1.log b2.log
```

O pacote jogável atualizado ocupa 442.476 bytes em `main.clrn` e 92.781 em `assets.bin`. O bloco contíguo de imagem e BSS continuou em 4.046.976 bytes. O primeiro tick levou 661,329 ms com 540 nós e nenhum heap Duktape para o aplicativo. Na janela de 12 quadros com toque, o CelerOS mediu 3,76 FPS. O tempo interno do diagnóstico exclui o intervalo entre chamadas do aplicativo e não representa a taxa de apresentação na tela.

### Sincronização com a física na S31

Em cada passo da simulação, a C3D visita os oito sensores de raio da cena por ordem de nó. O [runtime](../platforms/godot/aot/runtime.h) mantém um bit por posição e retira o sensor ao destruir o nó. Ao integrar e ler os corpos rígidos, a [ponte 3D](../platforms/godot/aot/space.h) usa um segundo conjunto de bits que inclui as posições reservadas para projéteis. A última rotação de cada eixo fornece o seno e o cosseno enquanto o ângulo tiver os mesmos bits. A frequência de amostragem dos sensores continua igual à da física.

Na Guition S31, as duas versões do diagnóstico usaram o mesmo objeto compilado do Bullet, a mesma geometria compacta, a mesma cena e a mesma sequência de toques. O módulo passou de 520.756 para 520.980 bytes e a BSS caiu de 3.672.672 para 3.672.240 bytes. Cada versão executou dois percursos de 64 quadros e 1.024 passos. Os resumos acumulados da física e dos pixels RGB565 e as contagens de linhas de contato coincidiram nos oito pontos de cada percurso. Os tempos abaixo são medianas das médias em ms por quadro.

| Etapa | Anterior | Atual | Variação |
| --- | ---: | ---: | ---: |
| Integração por script e envio ao Bullet (`push`) | 18,248 | 17,073 | −6,44% |
| Sensores (`cast`) | 27,228 | 25,332 | −6,96% |
| Leitura dos corpos (`pull`) | 4,500 | 2,694 | −40,14% |
| Soma das três etapas (`sync`) | 49,976 | 45,099 | −9,76% |
| Passo do Bullet (`step`) | 58,691 | 58,273 | −0,71% |
| Quadro completo | 219,972 | 214,853 | −2,33% |

O tempo de `sync` exclui o passo do Bullet. O [comparador](../tests/godot_archipel_profile.py) calcula essa soma quando os dois conjuntos de registros incluem `push` e `pull`. Para comparar duas versões, use `python3 tests/godot_archipel_profile.py --before ref1.log ref2.log --after new1.log new2.log`. A versão jogável desta exportação ocupa 522.512 bytes. Os tempos da tabela foram medidos no diagnóstico de comandos fixos. O teste de interface abaixo usou uma compilação anterior do Bullet e deve ser comparado apenas dentro da própria série.

### Perfil do filtro na S31

O [diagnóstico](../tests/fixtures/platformer_archipel/profile.cpp) de 519.396 bytes fixa os comandos e o relógio do jogo. Medimos duas execuções por versão, cada uma com 64 quadros e 1.024 passos. As assinaturas acumuladas da física e da imagem RGB565 e as contagens de linhas de contato coincidiram nos oito pontos de controle. A tabela mostra a mediana dos tempos médios de processamento em ms por quadro. As colisões já entram na coluna da física.

| Filtro | Interface e efeitos | Física | Colisões | Consultas | Quadro completo |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 35,326 | 59,621 | 46,343 | 24,936 | 226,785 |
| Mistura única em áreas uniformes e paleta pré-calculada | 29,878 | 58,657 | 45,415 | 25,279 | 220,817 |
| Com divisão em duas faixas | 25,425 | 60,813 | 47,488 | 24,945 | 216,800 |

O tempo de interface caiu 28,03% e o tempo total caiu 4,40%. O tempo da física subiu 2,00% entre as versões extremas. Os testes não isolam a causa dessa variação. No PC, as onze capturas da C3D continuaram idênticas byte a byte. O [teste do joystick](../tests/fixtures/platformer_archipel/replay.cpp) compara cada canal com a equação escalar, inclusive com recorte, espelhamento, modulação e recusa da tarefa pelo segundo núcleo.

Para comparar os logs, guarde um percurso por arquivo. O comparador também aceita os diagnósticos antigos sem `ui` e omite essa métrica quando faltar na referência.

```sh
python3 tests/godot_archipel_profile.py --before base1.log base2.log --after final1.log final2.log
```

O Linux abriu a cena e a interface de toque e encerrou após 120 quadros. No emulador Android 36.1, a primeira abertura do APK encerrou durante a rotação da tela. Na segunda abertura, em paisagem a 1280 × 720, o joystick moveu o personagem. A causa do encerramento inicial ainda não foi isolada. O Windows foi exportado sem execução. Na S31, a malha simplificada do personagem ainda mostra espaços entre as peças durante o movimento. O teste com toques individuais não cobre multitoque simultâneo.

## O que o teste verifica

O [roteiro Godot](../tests/fixtures/platformer_archipel/reference.gd) e o [roteiro C++](../tests/fixtures/platformer_archipel/replay.cpp) posicionam o jogador nas coordenadas de cada moeda, na ordem da árvore. As colisões acionam o sinal, o script atualiza o contador e a animação esconde a malha. Os roteiros não escrevem no contador. Algumas moedas estão empilhadas e uma só passagem pode coletar duas. Por isso, a comparação verifica o nome de cada moeda visitada, a pontuação, o texto de CoinCount e a lista de malhas ocultas após cada deslocamento. Os 73 registros coincidiram, com 73 moedas ao final. O teste C++ reabre a cena quatro vezes e verifica o retorno do estado inicial, a primeira coleta e a reutilização de memória.

O projeto tem 533 definições, 529 nós vivos no início, cinco scripts, 14 funções nativas e 82 posições para corpos, incluindo três projéteis. O jogador ocupa o índice 78. A coleta testa diretamente os sinais entre corpos com índices acima de 63. O renderizador usa uma única geometria para as 73 moedas, com posição, rotação, visibilidade e recorte de câmera por instância. As malhas com animação ficam separadas das que têm a rotação gravada nos vértices. Corpos móveis e esqueletos mantêm seus próprios índices. O orçamento de triângulos continua compartilhado pelo quadro.

## S31

A configuração usada nos primeiros testes na placa tinha `nodes=480`, `bullet_kib=1432`, `instances=3`, `scale=2` e limite de 16 passos por quadro a 120 Hz. Com 1.056 KiB para o Bullet, a montagem da grade falhou. Com 1.248 KiB, a criação do corpo 65 falhou. Com 1.432 KiB e propriedades alocadas conforme o uso, a Guition S31 com CelerOS 1.22.0 e API 70 abriu o módulo inicial de 520.480 bytes com bloco contíguo de 4.182.960 bytes e heap Duktape do aplicativo igual a zero. O módulo deixa 3.808 bytes até o limite de arquivo e 11.344 bytes até o limite de imagem mais BSS.

Na primeira versão, as últimas três amostras em repouso foram 3,82, 3,90 e 3,89 FPS. Um toque de avanço moveu a câmera. O tiro elevou a contagem de corpos rígidos de quatro para cinco e os nós vivos de 456 para 460. Em Lookout, a captura após o avanço mostrou 2 no contador, com duas moedas ainda visíveis no grupo inicial. A coleta completa foi testada em replay no PC. Na placa a simulação ficou abaixo do ritmo de 120 passos por segundo.

## Custo da árvore de nós e dos contatos

No APP1 3D, o compilador identifica os scripts com `_process`, `_physics_process` e `_integrate_forces`. Scripts que só tratam sinais deixam de consumir chamadas a cada passo. Timers e animações continuam na fase configurada. A coleta de memória da árvore esparsa percorre as propriedades alocadas em sequência e ignora os valores liberados.

Em cenas com mais de 32 posições para corpos, a C3D sincroniza áreas e corpos estáticos na criação e quando a pose ou os filhos de colisão mudam. Os personagens e os corpos rígidos continuam na sincronização de cada passo. Uma leitura do conjunto de contatos do Bullet identifica os candidatos à consulta detalhada. A união dos candidatos atuais e anteriores preserva a saída de um contato, mesmo quando desaparece o último ponto. O processamento segue a ordem dos índices dos corpos.

O teste nativo também desloca uma moeda em repouso até o jogador, desativa sua forma, reativa a forma e devolve a moeda à posição inicial. Verifica o contato em cada transição e exige apenas um ponto. Outro teste retém uma lista com texto em uma propriedade, destrói o nó e verifica se a lista deixa de ficar marcada.

### Comparação na Guition S31

Foram quatro partidas em ordem A, B, B, A na mesma placa com API 70. A é o módulo inicial e B tem as otimizações acima. Em cada partida, com a câmera inicial parada e os inimigos ativos, foram usadas as três últimas janelas completas do perfil antes de qualquer toque. A tabela mostra a mediana das seis janelas de aproximadamente três segundos por versão. Todas executaram 16 passos por quadro e redesenharam todos os quadros.

| Medição | A | B | Variação |
|---|---:|---:|---:|
| Quadros/s | 3,875 | 4,340 | +12,00% |
| Passos de física/s | 62,10 | 69,54 | +11,98% |
| Tempo do módulo por quadro | 249,57 ms | 221,25 ms | −11,35% |
| Resolução da física | 67,02 ms | 68,01 ms | +1,48% |
| Sincronização total | 68,09 ms | 53,22 ms | −21,85% |
| Envio ao Bullet, incluído na sincronização | 32,07 ms | 18,79 ms | −41,42% |
| Desenho 3D | 18,57 ms | 18,73 ms | +0,87% |
| Demais tarefas | 95,63 ms | 82,19 ms | −14,06% |

O módulo B ocupa 521.136 bytes e requer um bloco de 4.183.712 bytes, com folgas de 3.152 e 10.592 bytes, respectivamente. As três capturas RGB565 do teste nativo no PC coincidiram byte a byte com as de A. A taxa medida ainda é inferior aos 120 passos por segundo configurados. O ganho mede a diferença entre duas versões nativas da C3D na câmera inicial. Não mede o custo do Duktape nem prevê o desempenho em combate.

## Percurso de física reproduzível na S31

A opção `--s31-replay` exporta um diagnóstico separado chamado NIslandTest. Os comandos abaixo geram o aplicativo jogável e o diagnóstico a partir do mesmo projeto. Sem `--all`, o teste só conserva o ZIP de diagnóstico.

```sh
.venv/bin/python tests/godot_archipel.py --all build/archipel/export \
    --s31-replay build/archipel/export/percurso.zip
```

Ao abrir NIslandTest, o personagem dispara, anda e salta. O teste simula 16 passos por quadro e volta ao launcher ao fim de 64 quadros. O relógio do jogo avança de forma determinística. Os tempos do perfil vêm do relógio físico da placa. A leitura dos pixels fica fora de `total`. A soma de controle das posições, rotações e velocidades dos corpos rígidos é atualizada durante a simulação, com o mesmo custo nas versões comparadas.

Guarde as linhas `ISLAND k=` do log da S31. O buffer do sistema pode perder as primeiras linhas antes do fim da partida. Capture também durante a partida e concatene os trechos da mesma execução. O comparador aceita linhas idênticas repetidas. Cada arquivo deve conter um único percurso, do quadro 8 ao 64, sem misturar partidas. Use a mesma placa, perfil e revisão do jogo para os dois grupos.

```sh
python3 tests/godot_archipel_profile.py --before a1.log a2.log --after c1.log c2.log
```

O comparador exige que as oito amostras cumulativas dos corpos e do RGB565 coincidam e que o Bullet processe a mesma quantidade de linhas de contato por intervalo. Ele calcula o tempo médio por quadro de cada percurso e compara as medianas. A correspondência dos resumos detecta regressões entre os módulos da S31. A comparação com o Godot continua a cargo dos testes de coleta e de trajetória no PC.

### Limites espaciais de Area3D e consultas de RayCast3D

O Bullet recebe o limite expandido da área no primeiro passo. Em seguida a C3D conserva esse limite enquanto a área está parada, atualizando a lista de objetos do DBVT na ordem original. Uma mudança de pose atualiza o limite imediatamente. Ao trocar a forma ou reinserir o corpo, o identificador do novo proxy força outro cálculo. Para comparar com a atualização completa, exporte com `C3D_AREA_BOUNDS=0`. O teste de desativação e reativação da forma exercita a troca do proxy.

Cada RayCast3D envia os extremos, a máscara e as opções em uma chamada nativa. A conversão Q16.16, as exclusões, o limite de um resultado e a consulta do Bullet são os mesmos do envio por registradores. ShapeCast3D mantém o caminho com dados de forma e margem.

Na Guition S31 com CelerOS 1.22.0 e API 70, o ensaio incluiu dois percursos de cada versão na ordem A, B, B, A, C, C. Todas as versões deste ensaio já incluem as otimizações da árvore de nós. A é a referência com atualização completa dos limites e envio por registradores. B reaproveita os limites. C também agrupa os dados dos raios. Os seis percursos coincidiram nos oito pontos de comparação.

| Tempo por quadro | A | B | C | De A para C |
|---|---:|---:|---:|---:|
| Detecção de colisões | 57,341 ms | 49,534 ms | 49,538 ms | −13,61% |
| Passo completo do Bullet | 71,998 ms | 64,165 ms | 64,301 ms | −10,69% |
| Consultas de nós de raio | 29,627 ms | 29,628 ms | 26,832 ms | −9,43% |
| Módulo completo | 243,240 ms | 233,436 ms | 230,646 ms | −5,18% |

A detecção de colisões faz parte do passo completo do Bullet. A linha de consultas inclui o cálculo da posição dos raios na árvore. A medição corresponde ao percurso misto e não deve ser comparada diretamente à câmera parada da seção anterior.

Em uma segunda medição, com os aplicativos jogáveis e a câmera inicial parada, a mediana das três últimas janelas completas passou de 4,41 para 4,67 FPS e de 70,64 para 74,83 passos por segundo. O jogo ainda avança mais devagar que o relógio real. O módulo jogável de 521.296 bytes ocupa 4.183.872 bytes contíguos. O diagnóstico ocupa 523.112 bytes em arquivo e 4.185.536 bytes na memória. Ambos iniciaram sem heap Duktape do aplicativo.

## Contador de moedas em perspectiva

O projeto exportado usa as cinco camadas de Label3D do jogador com [Billboard e Fixed Size](godot-ui.md#contador-visível-ao-girar-a-câmera). As diferenças entre camadas estão no deslocamento em pixels, para que uma aproximação da câmera não transforme o número em várias cópias lado a lado. O teste local compara as 73 coletas com o Godot e confere os eixos e a escala da legenda. O executável Linux e o APK no emulador Android 36.1 mostraram o zero acima da cabeça do personagem. O movimento por toque também foi verificado no Android.

Na S31, o módulo jogável de 521.648 bytes abriu com 456 nós, 4.184.224 bytes contíguos e heap Duktape do aplicativo igual a zero. Antes e depois do avanço, o contador permaneceu visível. Duas capturas de Lookout mostraram o contador com uma e duas moedas. Na segunda, o número permaneceu legível acima da cabeça do jogador. A mediana das últimas três janelas com a câmera inicial em repouso foi de 4,37 FPS e 70 passos físicos por segundo. Na medição anterior foram 4,67 FPS. O centro de massa dos inimigos mudou entre as versões, portanto as medições não isolam o custo do texto.

Dois percursos de 1.024 passos do mesmo diagnóstico de 523.464 bytes produziram os mesmos resumos do estado físico, do RGB565 e a mesma quantidade de linhas de contato nas oito amostras. Os tempos médios de quadro foram 237,21 e 235,24 ms. Os valores de estado e imagem deste diagnóstico devem ser comparados somente entre execuções desta versão.

## Busca de nós e custo da interface

O GDScript do jogador consulta `%CoinCount` cinco vezes por passo. Na cena inicial, a implementação anterior percorria 447 posições para cada busca. Com 16 passos por quadro, isso corresponde a 35.760 verificações. O novo [índice de nomes por proprietário](godot-native-app.md#caminhos-e-instâncias-de-cena) identifica apenas os candidatos marcados como únicos. Não há cache de ponteiros para nós que possam ter sido destruídos.

Na S31, o primeiro percurso de referência levou 237,210 ms por quadro. O segundo levou 235,244 ms. Um percurso completo com o índice levou 206,935 ms, uma queda de 12,76% em relação ao primeiro. Os oito resumos de estado físico, imagem e contagem de linhas do Bullet coincidiram. A segunda tentativa com o índice foi interrompida e ficou fora da comparação. Trata-se de uma medição preliminar de tempo total, sem isolamento do custo de cada chamada.

Na revisão seguinte, o exportador também eliminou a passagem por controles 2D em cenas totalmente 3D. A ocupação máxima do conjunto de propriedades no replay de coleta caiu de 3.634 para 2.970 posições. Com as novas consultas de Node, o aplicativo jogável ocupa 517.296 bytes e o bloco de imagem mais BSS ocupa 4.158.752 bytes. No PC, a comparação dos dois caminhos de desenho preservou os resumos de imagem e dos corpos a cada quadro do percurso, além dos três quadros RGB565 da coleta. Essa revisão ainda precisa de nova medição na placa.

## Giro das moedas no AnimationPlayer

O gerador preserva a animação `spin` da cena original. A faixa de rotação completa uma volta em dois segundos. As 73 moedas usam uma única geometria na C3D, mas cada uma mantém sua própria posição, orientação, visibilidade e tempo de reprodução. Ao tocar o jogador, a moeda troca para `take`. Esconder uma delas não interrompe a animação das demais.

O teste compara a origem e os três eixos de duas moedas no Godot e no renderizador nativo em cinco instantes. Uma permanece em 0,625 s enquanto a outra completa uma volta. Com câmera e física paradas, as capturas `archipel-spin-a.png` e `archipel-spin-b.png` mostram dois ângulos. O teste exige mudança na imagem e igualdade byte a byte ao voltar ao primeiro ângulo. Também verifica a amostragem linear dos dígitos de [Label3D](godot-ui.md#contador-visível-ao-girar-a-câmera).

Com o giro e o filtro linear do contador, o módulo jogável ocupa 518.096 bytes e o bloco contínuo de imagem e BSS ocupa 4.160.720 bytes. No replay nativo no PC, alterar só o tempo da animação modificou 1.896 pixels em 1024 × 600. Os resumos dos corpos após cada um dos 64 quadros do percurso de 1.024 passos coincidiram com os da versão anterior. As medições de desempenho na placa das seções anteriores foram feitas antes da restauração do giro.

## Partículas de coleta

O projeto inclui os 73 nós `CPUParticles3D` da cena de moeda e usa `nodes=544`. A trilha discreta de `take` dispara uma rajada de 16 partículas na superfície de uma esfera de 0,4 m. A máscara, o degradê de cor e a curva de tamanho são compartilhados. Cada emissor mantém a posição inicial e a idade da própria rajada. O sorteio de direções e tempos de vida é independente do gerador de números aleatórios do jogo.

O teste registrou a mesma sequência de 73 disparos no Godot e no C++ no PC, inclusive ao coletar moedas empilhadas. O JSON exportado contém os pares de moeda visitada e emissor ativado em `emissions`. Em `archipel-burst-start.png` e `archipel-burst-peak.png`, a física e a câmera permanecem paradas. A primeira rajada mudou 5.327 pixels após 100 ms. A imagem ao final voltou a coincidir com a inicial. Não há comparação pixel a pixel com o renderizador do Godot.

A versão com partículas ocupa 520.336 bytes no arquivo e 4.182.336 bytes de imagem mais BSS. O APP1 compartilha os valores iniciais idênticos da árvore, resolve conexões locais pelos índices de cada instância e guarda o nome de animação pelo identificador da string. No PC, o percurso de 1.024 passos sem coleta produziu os mesmos resumos físicos e de imagem em cada um dos 64 quadros, com e sem os emissores de moeda. O diagnóstico com os emissores ocupa 522.312 bytes. O executável Linux abriu e, no emulador Android 36.1, Lookout mostrou a primeira coleta e movimento por toque. A medição desta versão na S31 continua pendente.

## Limitações

A cena adapta a iluminação, a interface de toque, a complexidade das malhas, as partículas e as animações conforme [Pilot](godot-platformer.md) e [Patrol](godot-patrol.md). A moeda usa material sem iluminação e sem o efeito de brilho original. O recorte da grade pode deixar objetos distantes visíveis além do chão desenhado. O APP1 ainda não reproduz o áudio do jogo. Os testes de coleta não demonstram paridade da trajetória dos inimigos após colisões nem que seja possível percorrer a fase inteira por toque.

O executável Linux encerrou normalmente com ALSA em saída nula. O driver fictício de áudio registrou cinco instâncias pendentes e um recurso em uso no encerramento. O APK iniciou e respondeu ao controle de movimento no emulador Android 36.1. O executável Windows foi gerado sem execução local.
