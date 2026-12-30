# PinPal Bowling na Guition S31

O [PinPal Bowling de Dechode](https://github.com/Dechode/Bowling-Game/tree/960483a126c5ad7c6808f34ec005e07672205f51) é um jogo Godot com licença MIT. O teste parte do menu original, escolhe **Practice**, carrega a pista e faz dois lançamentos. Exercita dois arquivos de cena de nível superior, oito scripts, o autoload GameManager, dez pinos com RayCast3D, a bola, a área de chegada, a câmera, os temporizadores e o placar. Os testes usam as ações do InputMap e o código de pontuação do próprio projeto.

No PC e no Android, os templates do Godot executam o jogo. A S31 tem dois caminhos. O padrão usa Duktape para scripts e árvore, com Bullet e rasterizador nativos. Com [APP1](godot-native-app.md), a C3D traduz os oito scripts e a árvore para C++ e liga tudo no mesmo módulo RISC-V. Os dados de execução incluem o código e os recursos necessários para o PinPal. O áudio ainda não toca na placa.

## Reproduzir

Instale o [ambiente de física](godot-physics.md), Godot 4.8 com templates de exportação, a biblioteca compartilhada libmeshoptimizer e a fonte DejaVu Sans Mono. A S31 precisa do firmware com CLRN e de microSD. Use apenas código de confiança. A importação roda no computador e os módulos nativos têm acesso privilegiado na placa.

O primeiro comando baixa a revisão fixa em uma pasta temporária e testa a versão original. O segundo gera também os quatro pacotes com a correção de um lançamento curto. Com um checkout limpo da mesma revisão, acrescente `--local caminho/do/checkout` para dispensar o download.

```sh
.venv/bin/python tests/godot_bowling.py
C3D_PROFILE=1 .venv/bin/python tests/godot_bowling.py --fix-miss --all build/pinpal
```

O [ajuste opcional](../tests/fixtures/pinpal/timeout.patch) só é aplicado a uma cópia do jogo. No original, se a primeira bola parar antes da área de chegada, o temporizador chama `reset_pins()` com a referência da bola ainda nula. O erro foi observado também no Android. A cópia fornece a referência antes da chamada. A C3D não faz alterações específicas para o boliche durante a exportação.

Para exportar um projeto já disponível, use a [CLI ou o diálogo do editor](godot-projects.md). No emulador Android, selecione **Mobile (Vulkan)**. O shader original excedeu o limite de uniformes no OpenGL ES do SwiftShader testado.

```sh
C3D_PROFILE=1 .venv/bin/python platforms/godot/export.py caminho/do/jogo \
    --all build/jogo --android-renderer mobile \
    --touch move_left,move_right:turn_left,turn_right,launch
```

Use **Move** para deslocar a bola e **Turn** para ajustar a direção. Mantenha **Launch** pressionado até encher a barra e solte. Na S31, use dois dedos na área central para sair. No PC, use A/D, setas esquerda/direita e espaço. A CLI também aceita `--deploy PORTA` com as mesmas ações no lugar de `--all` e `--android-renderer` para instalar na placa.

## Jogo nativo na S31

Configure o [GDNC e o firmware APP1](godot-native-app.md). No diálogo de exportação em lote marque **Jogo em C++ (APP1)**. Para repetir os testes de exportação, abra um terminal na raiz da C3D. O primeiro comando exporta também Linux, Windows e Android. O segundo exercita o botão do editor com o checkout original.

```sh
C3D_PROFILE=1 C3D_APP_SCALE=4 .venv/bin/python tests/godot_bowling.py \
    --native-app --fix-miss --all build/pinpal-app1
.venv/bin/python tests/godot_batch.py --native-app caminho/do/checkout
```

O [teste C++](../tests/godot_bowling.cpp) compila o código gerado para o PC com AddressSanitizer e UndefinedBehaviorSanitizer, liga os objetos do Bullet e reproduz os toques. Verifica as cenas, os pinos, a trajetória da câmera, os lançamentos, o retorno por tempo, o movimento lateral, a rotação e a atualização do placar. Os sanitizadores cobrem a unidade gerada e o rasterizador. A biblioteca de física é reutilizada do cache.

A instalação final no microSD verificou quatro arquivos, incluindo `main.clrn` com 502.496 bytes de imagem e 3.478.460 bytes de BSS. O CelerOS registrou `app heap Duktape=0`, 13 nós no menu e 124 na pista. O perfil de bancada com `C3D_PROFILE=1` registra médias em janelas de três segundos. `fps_x100` mede a frequência do laço em centésimos de FPS, incluindo apresentação. Os demais tempos são médias em microssegundos por quadro. `solver` inclui o passo de Bullet, `sync` inclui corpos, sinais e raios, `draw` inclui poses e rasterização e `other` inclui scripts, interface e demais trabalho do módulo. `peak` mede bytes na arena de física.

| S31, API 70 | Pista em repouso | Primeira jogada | Desenho durante a jogada |
| --- | ---: | ---: | ---: |
| Duktape e módulos nativos, partida anterior | 2,30–2,35 FPS | 1,41–1,66 FPS | 69–75 ms |
| APP1, 512 × 300, raios a cada passo | 4,63–4,64 FPS | 3,22–3,94 FPS | 132–139 ms |
| APP1, 256 × 150, raios no último passo | 7,62–7,67 FPS | 4,63–4,64 FPS | 74–78 ms |

A terceira medição foi feita antes do ajuste de legibilidade das fontes. As duas medições APP1 registraram seis pinos na primeira bola. A terceira registrou mais um na segunda. Na repetição com o ajuste de fonte e o pacote final a S31 registrou quatro e zero, com o segundo lançamento concluído pelo temporizador. O jogo voltou para a próxima rodada e saiu pelo gesto de dois dedos. As trajetórias variam. As mudanças de resolução, sincronização e carga de contatos impedem atribuir toda a diferença entre linhas ao Duktape. O limite de oito passos a 60 Hz reduz a velocidade simulada abaixo de 7,5 FPS.

## Desempenho e limites

- A cena tem 24 objetos. O [redutor](../platforms/godot/dynamics/lod.py) diminuiu 13.362 triângulos visuais para 4.866. O pacote final tem 4.738 de um limite de 5.000. A renderização manteve seis das oito luzes. As formas de colisão originais permanecem separadas. Os objetos que usam a mesma forma compartilham as coordenadas em Q16.16 no pacote.
- 4.284 faces usavam uma única célula de paleta por triângulo. Gravar essas cores nas faces liberou a capacidade de texturização para a bola e o fundo. As duas vistas de teste no renderizador do PC tiveram zero descartes pelo limite e zero substituições por falta de textura.
- A simulação usa passos de 1/60 s, com até oito por quadro. Em sobrecarga, o relógio do jogo desacelera para manter os temporizadores alinhados com a simulação. A frequência de física configurada não indica os FPS na placa. Com `C3D_PROFILE=1`, `tree_ms` inclui scripts, ponte, física e montagem do canvas. `render_ms` inclui o envio das poses e a chamada de desenho.
- Na reprodução no PC com oito passos por quadro, as chamadas à ponte passaram de 464.243 para 236.503 ao consultar os raios apenas no último passo quando só são lidos em `_process`. Compactar os contatos reduziu o total para 191.615. A partida manteve o resultado de cinco mais um pino. O [teste](../tests/godot_bowling.js) verifica o resultado com e sem a otimização de raios, alterna entre um e oito passos por quadro e mede chamadas, sem presumir que todos os dispositivos tenham a mesma trajetória.
- Esta rota suporta uma cena espacial e menus 2D. A máscara dinâmica de visibilidade cobre até 32 objetos. A interface é aproximada. Não há reprodução dos efeitos sonoros na S31. O custo do Bullet, da ponte e dos scripts continua alto durante os contatos.

## Validação do jogo

| Ambiente | Evidência |
| --- | --- |
| Guition S31, CelerOS 1.22 e API 70, perfil padrão | 14 arquivos verificados no microSD. O jogo registrou 7 pinos na primeira bola e 2 na segunda. |
| Linux x86-64 | Executável em Xvfb com renderização por software e teclado. Placar de 7 após o primeiro lançamento. |
| Android | APK de teste em emulador API 36.1, Vulkan SwiftShader. Toque em Practice, carga de Launch e 7 pinos no log. |
| Windows x86-64 | Executável exportado, sem teste de execução. |

Na S31, as janelas de três segundos com a pista montada e parada ficaram em 2,30–2,35 FPS. Na primeira colisão, foram registrados 1,41–1,66 FPS, com 532–631 ms de atualização e 69–75 ms de desenho. Depois de recolher os sete pinos, a placa chegou a 3,24 FPS. Na segunda jogada, chegou a 2,35 FPS durante os contatos. São amostras de uma partida, sujeitas à carga da captura de tela e à variação da simulação. A redução de chamadas medida no PC não implica ganho proporcional de FPS.

Uma versão anterior reiniciou a placa por watchdog. O laço de apresentação passou a ceder pelo menos um tick por quadro mesmo quando a troca do framebuffer já terminou. Os testes seguintes completaram as duas jogadas sem reiniciar. O watchdog continuou ativo.

Para conferir as regressões sem a placa, execute também `.venv/bin/python tests/godot_spatial.py` e `.venv/bin/python tests/godot_dynamics.py`. O primeiro testa as paletas, a validação antes da simplificação nativa, o compartilhamento de coordenadas e a frequência das consultas. O segundo cobre cenas Box2D, Bullet e mistas.

## Menu de toque

Para gerar a variante em português, configure o [perfil APP1](godot-native-app.md) e execute na raiz da C3D.

```sh
.venv/bin/python tests/godot_bowling.py --native-app --touch-menu --fix-miss --all build/pinpal-toque \
    --project-zip build/pinpal-toque/projeto-godot.zip
```

O argumento opcional `--project-zip` cria um arquivo novo com a pasta `bowling`, o addon, o preset **CelerOS S31** e o perfil de exportação. Extraia o ZIP e importe `bowling/project.godot` no Godot 4.8. Em [Ferramentas](godot-projects.md), escolha a pasta da C3D e o GDNC da máquina. Para repetir o teste mantendo o projeto anterior, use outro nome de ZIP ou omita esse argumento.

A opção `--touch-menu` aplica [este tema](../tests/fixtures/pinpal/menu.patch) na cena do menu de uma cópia temporária. O fundo original e os sinais são preservados. O painel usa o tema do Godot com botões maiores e uma superfície escura para leitura dos créditos. O grupo `c3d_hide_touch` esconde a sobreposição de controles no menu Android. O ajuste de bola curta é independente e pode ser omitido. Sem as duas opções o teste usa o jogo original.

Com `--native-app --touch-menu`, a cópia recebe o [perfil de exportação](../tests/fixtures/pinpal/c3d.export.json). O mesmo arquivo funciona pelo editor e por `export.py --all`. O perfil reserva 160 nós e 1.152 KiB para o Bullet, usa ampliação 2×, ativa a pintura rápida e registra tempos. A imagem APP1 de 518.232 bytes requer 3.504.252 bytes contínuos para carga. O projeto adaptado usa `canvas_items` e `expand` para manter os botões visíveis em janelas menores e usa o renderizador Mobile no PC. No teste em Linux a pista perdeu detalhes nas áreas claras com OpenGL. O perfil escolhe Mobile também para o APK.

No menu, toque em **Créditos**, arraste o texto ou o indicador dourado e toque em **Voltar**. Selecione **Jogar**. Na pista, as setas à esquerda deslocam a bola, as curvas à direita giram a mira e o botão amarelo carrega o arremesso até soltar. No PC, use A e D, as setas esquerda e direita e a barra de espaço.

A versão instalada na S31 com CelerOS 1.22.0, API 70, tinha 522.260 bytes de arquivo CLRN, 3.374.780 bytes de BSS e heap Duktape do aplicativo igual a zero. O menu, os créditos e a posição após arrastar coincidiram com a prévia C++ em RGB565. O arremesso físico registrou seis pinos. No emulador Android de 1200 × 540, as telas de menu e de partida foram verificadas com troca de controles e um arremesso de sete pinos. A entrada e a partida também foram verificadas no executável Linux. O executável Windows foi gerado sem execução.

O tamanho do módulo varia com o compilador e a configuração. O pacote medido ficou 2.028 bytes abaixo de 512 KiB. Para abrir espaço, o gerador grava as propriedades iniciais em tabelas compartilhadas de valores e texto UTF-8. A montagem da árvore em C++ percorre a tabela por cena, inicializa cada script e aplica as propriedades exportadas antes das conexões e dos callbacks de entrada.

### Menu e pista com dois núcleos

Em nova rodada na S31 com [JOB1](godot-native-app.md#usar-os-dois-núcleos-da-s31) e `C3D_PROFILE=1`, o menu com 14 nós, os créditos e o conteúdo após a rolagem coincidiram pixel a pixel com a prévia C++ em RGB565. O jogo abriu a pista de 124 nós, processou o arremesso e voltou à posição inicial com cinco pontos no placar. O módulo medido ficou com 524.132 bytes, apenas 156 bytes abaixo do limite de 512 KiB. Desative a instrumentação para deixar mais espaço na exportação.

Nesta medição anterior, a reserva de memória do Bullet foi de 1.536 KiB. Reduzi-la a 640 KiB permitiu abrir o menu, mas gerou erro 70 ao montar a pista no dispositivo. Com a reserva padrão, o pico registrado foi de 545.119 bytes. O contador soma as solicitações ativas e exclui o espaço consumido pelo alocador. Um replay no PC usa o alocador do sistema e não exercita esse limite da S31.

Em uma janela de carga alta durante a jogada, a S31 registrou 3,24 ciclos/s, 25,95 passos físicos/s, 162,39 ms no solver e 80,48 ms no desenho por ciclo. Após o arremesso, uma janela registrou 5,80 ciclos/s e 46,40 passos/s. O jogo solicita 60 passos/s e o limite de oito passos por ciclo ainda provoca câmera lenta.

### Placar e medidor de força

A opção `--touch-menu` também aplica o [painel da pista](../tests/fixtures/pinpal/hud.patch) na cópia temporária. Em `scenes/alley.tscn`, edite o `Panel` com `StyleBoxFlat`, os dois `Label` e o `TextureProgressBar`. O script `scenes/ui.gd` exibe a rodada começando em 1 e a pontuação em português. A barra mede a força enquanto o botão está pressionado. O projeto de origem permanece intacto.

No APP1 3D, a barra usa as três camadas do Godot, com transparência, tintas, deslocamento de `texture_progress` e recorte nos quatro sentidos lineares. As imagens são preparadas na escala da interface. Um fundo transparente, como o da cena original, deixa a pista visível. O exportador recusa preenchimento radial. O perfil atual também permite [esticamento em nove regiões](godot-ui.md#medidores-com-textureprogressbar). O pacote jogável desta medição tem 521.476 bytes de CLRN, incluindo cabeçalho e relocações, e 3.071.436 bytes de BSS.

Neste ensaio, `godot_bowling.py` configurava `C3D_APP_NODES=160` e `C3D_APP_BULLET_KIB=1280` para o PinPal nativo. Na pista, 125 nós ficaram ativos. A reserva reduziu o tamanho de imagem mais BSS em 314.848 bytes. Na S31, o carregador precisa de cerca de 3,59 MB contíguos de PSRAM. Com os limites gerais da engine, uma reabertura falhou mesmo com 7,7 MB livres porque o maior bloco disponível tinha 3.866.624 bytes. Para diagnosticar falhas, compare `largest_block` em `celerctl info` com o tamanho informado pelo carregador em `celerctl logcat --dump`. O ajuste diminui a pressão de memória e não corrige a fragmentação do sistema.

## Medir a física com entradas fixas

Com o ambiente APP1 configurado, execute os comandos abaixo. Para reutilizar o mesmo checkout da revisão fixada, acrescente `--local caminho/do/checkout` nas duas linhas.

```sh
C3D_HULL_SCAN=0 C3D_AREA_GUARDS=0 .venv/bin/python tests/godot_bowling.py --native-app --touch-menu --fix-miss --s31-replay build/pin-original.zip
C3D_HULL_SCAN=1 C3D_AREA_GUARDS=1 .venv/bin/python tests/godot_bowling.py --native-app --touch-menu --fix-miss --s31-replay build/pin-otimizado.zip --all build/pin-play
```

`build/pin-play/bowling.zip` contém o jogo interativo `NPinPalBowling`. Os outros dois ZIPs contêm o diagnóstico `NPinPalReplay`. Extraia cada um em uma pasta separada e instale a pasta completa com `celerctl apps install --sd --run caminho/NPinPalReplay`. Aguarde o retorno ao launcher antes de instalar o próximo. Salve as linhas `REPLAY k=` de cada execução em um arquivo separado. Se usar `celerctl logcat --dump`, colete durante a execução para evitar a rotação do buffer. Descarte linhas de testes anteriores.

```sh
python3 tests/compare_pinpal.py original.log otimizado.log
```

O [replay](../tests/fixtures/pinpal/profile.cpp) fixa o tempo simulado em 134 ms por ciclo e injeta toques pela entrada do jogo. O primeiro bloco registra 56 passos e os sete restantes registram 72 cada. A cada nove ciclos, `hash` resume os valores acumulados de posição, rotação, velocidade linear e angular lidos pela C3D. O comparador recusa blocos ausentes, conflitantes ou com estados divergentes. Os campos `solver` e `draw` acumulam microssegundos de tempo real por bloco. O primeiro inclui a chamada de simulação do Bullet inteira.

| Guition S31, CelerOS 1.22.0, API 70 | Referência | Otimizado |
|---|---:|---:|
| Passos físicos | 560 | 560 |
| Física acumulada | 6.910,496 ms | 3.916,075 ms |
| Média por passo | 12,34 ms | 6,99 ms |
| Desenho acumulado | 5.358,009 ms | 5.351,892 ms |
| Pinos derrubados | 5 | 5 |

Os oito valores de verificação coincidiram. A [busca em formas convexas e a filtragem dos sensores](godot-physics.md#suporte-convexo-e-sensores-no-app1) reduziram o tempo de física em 43,33% nesta jogada. Ambas as variantes usam C++ nativo com heap Duktape do app em zero. Este teste não mede a diferença para JavaScript nem prevê FPS em outros jogos.

Na partida interativa com a mesma configuração, os registros da S31 variaram de 4,15 a 7,51 ciclos/s nas janelas amostradas. Na janela de 4,15 ciclos/s, houve 33,26 passos físicos/s, com 97,69 ms de simulação e 80,86 ms de desenho por ciclo. O pico de solicitações simultâneas do Bullet foi de 545.119 bytes. O jogo ainda fica abaixo do ritmo de 60 passos/s durante o impacto.

## Desenho parcial na S31

Para medir apenas o renderizador, mantenha a mesma física, a suavização do tema e a escala 2 nas duas compilações. O primeiro comando força o quadro completo. O segundo ativa a atualização por faixas e a otimização da pintura que o teste usa por padrão.

```sh
export C3D_HULL_SCAN=1 C3D_AREA_GUARDS=1 C3D_APP_SCALE=2
C3D_APP_RETAIN_STRIPS=0 C3D_APP_FAST_PAINT=0 .venv/bin/python tests/godot_bowling.py --native-app --touch-menu --fix-miss --s31-replay build/pista-inteira.zip
C3D_APP_RETAIN_STRIPS=1 C3D_APP_FAST_PAINT=1 .venv/bin/python tests/godot_bowling.py --native-app --touch-menu --fix-miss --s31-replay build/pista-faixas.zip
```

Instale os dois diagnósticos separadamente e compare os logs como na seção anterior. O campo `rgb` acumula uma assinatura dos pixels RGB565 dos quadros 0 a 72, inclusive fora da região atualizada. A leitura ocorre após a cronometragem do desenho. O campo `pixels` soma as áreas dos retângulos publicados no bloco. O comparador rejeita imagens divergentes e comparações entre a versão antiga do diagnóstico e a atual.

Na Guition S31 com CelerOS 1.22.0, duas execuções por versão em ordem inversa produziram as médias abaixo. Em todas as quatro execuções os oito pares de assinaturas coincidiram e cinco pinos caíram.

| Medida por replay | Quadro completo | Faixas e pintura otimizada |
|---|---:|---:|
| Desenho acumulado | 5.329,555 ms | 3.971,725 ms |
| Física acumulada, 560 passos | 3.894,935 ms | 3.891,156 ms |
| Pixels publicados | 44.255.432 | 31.697.096 |
| Desenho nos cinco blocos com atualização integral | 3.464,924 ms | 3.355,492 ms |
| Desenho nos demais três blocos | 1.864,632 ms | 616,233 ms |

O desenho levou 25,48% menos tempo no total e 3,16% menos nos blocos em que todos os quadros exigiram a tela inteira. Esses tempos excluem a leitura da assinatura e a apresentação da tela. A câmera em movimento e os contatos entre os pinos ainda limitam o desempenho da partida. Para testar no PC, o programa compara os quadros completos com a reconstrução da imagem pelos retângulos publicados. O comando `.venv/bin/python tests/godot_rigidbody.py --scale 2` repete a verificação com objetos criados e removidos durante a simulação e trabalhadores em paralelo.

## Luzes da pista e sombras da interface

A pista tem oito refletores. A versão anterior descartava dois. Agora a árvore controla os oito e o rasterizador calcula sombras de contato da bola e dos dez pinos. O menu e o placar opcionais usam sombras de `StyleBoxFlat`. O atlas mantém quatro bits por pixel, com uma entrada transparente e 15 cores escolhidas apenas entre os pixels visíveis. Isso recuperou o branco dos pinos do menu.

Para reproduzir a exportação com as mesmas opções, use o ambiente APP1 e o comando abaixo.

```sh
C3D_HULL_SCAN=1 C3D_AREA_GUARDS=1 C3D_APP_SCALE=2 .venv/bin/python tests/godot_bowling.py \
  --native-app --fix-miss --touch-menu --all build/pinpal \
  --s31-replay build/roteiro.zip
```

Na Guition S31 com CelerOS 1.22.0 e API 70, a versão jogável registrou 14 nós no menu, 125 na pista e `app heap Duktape=0`. O módulo passou para 512.564 bytes de imagem e 3.105.980 bytes de BSS. O jogo usa 512 × 300 para a pista e 1024 × 600 para a interface. Com dois lançamentos por toque, a placa registrou cinco e zero pinos. O placar iniciou a segunda rodada com cinco pontos. Durante o primeiro lançamento, duas janelas de três segundos registraram 5,22 e 4,27 FPS.

| Média de duas repetições por versão | APP1 anterior | APP1 com luzes e tema |
|---|---:|---:|
| Desenho em 73 quadros | 3.976,712 ms | 3.969,087 ms |
| Simulação de 560 passos | 3.900,663 ms | 3.875,826 ms |
| Pixels publicados por repetição | 31.697.096 | 31.702.824 |

Os oito estados físicos coincidiram em cada comparação. As assinaturas de imagem coincidiram entre repetições da mesma versão. As duas versões desenham imagens diferentes. A redução de 0,19% no tempo médio de desenho é menor que a variação entre as repetições da versão nova.

Em um ensaio separado, depois de calcular as normais e dividir o trabalho entre os núcleos, a remoção de 320 triângulos opacos repetidos reduziu a pista de 4.738 para 4.418 triângulos. O tempo de desenho caiu de 4.126,933 para 3.916,458 ms em uma repetição por configuração. Os estados físicos e as assinaturas RGB565 permaneceram iguais. Essa economia ajudou a pagar o custo da iluminação.

A prévia nativa e as capturas da S31 coincidiram em RGB565 no menu, nos créditos e após rolar o texto. Nos quadros da pista e do placar capturados durante partidas independentes, houve diferenças em 20 e 545 pixels, respectivamente. A comparação de 174 quadros com entradas fixas no PC também verifica o redesenho parcial contra o integral. Os testes de luz fazem a troca de propriedades com a simulação pausada e exigem a restauração da imagem original.


## Créditos com quebra de linha e barra de rolagem

O tema de toque usa `Label.autowrap_mode` em modo inteligente, um `ScrollContainer` vertical e os estilos do próprio `VScrollBar`. O projeto Godot e o módulo C++ apresentaram 89 linhas, 824 unidades de largura útil e deslocamento máximo de 2.246 unidades. Essa igualdade de medidas não implica fontes ou imagens idênticas entre os dois renderizadores.

Para conferir o módulo compilado na S31, salve as capturas em 1024 × 600 com os nomes abaixo. Aguarde o fim de cada gesto antes de capturar. As coordenadas em pixels têm origem no canto superior esquerdo.

| Arquivo | Entrada depois da captura anterior |
| --- | --- |
| `menu.png` | Abrir o jogo |
| `credits.png` | Tocar em (210, 300) |
| `scroll.png` | Arrastar de (620, 446) até (620, 140) |
| `end.png` | Arrastar o indicador de (956, 201) até (956, 545) |
| `page.png` | Tocar no trilho em (956, 90) |
| `returned.png` | Tocar em Voltar em (210, 300) |

```sh
C3D_HULL_SCAN=1 C3D_AREA_GUARDS=1 .venv/bin/python tests/godot_bowling.py \
    --native-app --touch-menu --fix-miss --board-ui build/capturas
```

O comparador gera os quadros no PC, converte as capturas para RGB565 e falha ao detectar qualquer diferença. A versão da bancada mediu 517.560 bytes de imagem, 3.117.084 bytes de BSS e heap Duktape do aplicativo igual a zero. Em três aberturas e três fechamentos por versão, a média de `tick_us` passou de 256,0 para 244,3 ms ao abrir e de 159,5 para 151,1 ms ao fechar. Esse tempo é o processamento do quadro de soltura do toque, sem medir a latência física da tela. As duas variantes já usavam o tema novo. A segunda reaproveita as quebras de linha e arredonda a posição vertical acumulada.

## Custo da interface durante o lançamento

Com `C3D_PROFILE=1`, o campo `ui` de `APP1 split` mede a composição dos controles e dos botões de toque em microssegundos por quadro. É uma parcela de `other`. O replay registra `ui` e `total` acumulados em cada bloco, sem o cálculo da assinatura da imagem e sem a apresentação da tela. A medição de tempo começa com a pista ativa. As assinaturas RGB565 também cobrem a abertura do jogo. Para comparar dois registros, use `python3 tests/compare_pinpal.py antes.log depois.log`.

A composição calcula a cor e a opacidade constantes uma vez por trecho da linha. Quando a cor é opaca, grava o resultado diretamente. Os botões de toque descartam linhas fora do recorte, incluindo o deslocamento da sombra. No ESP32-P4, o compilador pode intercalar as operações de quatro pixels vizinhos.

Na S31, alternamos a ordem das versões em duas comparações com 1.280 KiB para o Bullet. A tabela mostra as médias por execução em milissegundos. Cada execução teve 560 passos de física, 31.702.824 pixels publicados e assinaturas iguais de imagem e estado físico nos oito blocos.

| Medida | Antes | Depois |
| --- | ---: | ---: |
| Interface | 883,631 | 497,383 |
| Desenho 3D | 4.214,143 | 3.986,244 |
| Física | 3.886,827 | 3.870,169 |
| Total do módulo | 9.919,948 | 9.284,796 |

A interface consumiu 43,7% menos tempo e o total caiu 6,4%. A variação de tempo do desenho 3D ocorreu sem mudanças no rasterizador neste ensaio. Os resultados medem duas versões nativas do mesmo jogo.

A versão jogável precisou de 3.635.328 bytes contíguos e falhou ao reabrir com maior bloco de 3.604.480 bytes. O teste do PinPal agora reserva 1.152 KiB para o Bullet. A imagem de 518.232 bytes e a BSS de 2.986.012 bytes couberam no mesmo bloco. A repetição preservou os oito pares de assinaturas. No lançamento por toque, cinco pinos caíram e o log registrou 4,79 e 4,38 FPS em duas janelas de três segundos. A composição da interface levou 9,825 e 9,862 ms por quadro nessas janelas.

## Fundo com proporção preservada

Use o [modo de cobertura do TextureRect](godot-ui.md#ajustar-imagens-com-texturerect) para preencher o menu com o centro da arte de 1191 × 853, mantendo a proporção e o espelhamento horizontal. A opção adicional aplica [um ajuste de cena](../tests/fixtures/pinpal/cover.patch) na cópia temporária. O nome passa a **PinPal Fit** para testar no microSD ao lado de NPinPalBowling. A opção de nome só separa os dois aplicativos na S31. Os dois APKs usam o mesmo identificador de teste se a pasta de entrada tiver o mesmo nome.

```sh
.venv/bin/python tests/godot_bowling.py --native-app --touch-menu --cover-menu --fix-miss \
    --project-zip build/pinpal-fit/projeto.zip --all build/pinpal-fit
```

Na S31 com CelerOS 1.22.0 e API 70, a variante compilou oito scripts e 40 funções. A imagem de 513.288 bytes e a BSS de 2.947.676 bytes exigiram um bloco contínuo de 3.460.972 bytes. A diferença de 43.280 bytes para o fundo pré-escalado inclui as mudanças no atlas e no código. O firmware registrou heap Duktape do aplicativo igual a zero. As telas iniciais do menu e dos créditos foram idênticas à prévia C++ em RGB565.

A partida chegou à segunda rodada com cinco pontos. Em duas janelas de três segundos no primeiro lançamento, o laço mediu 4,16 e 4,66 FPS. A interface custou 9,844 e 9,820 ms por quadro, o passo do Bullet 99,217 e 77,651 ms e o desenho 3D 77,929 e 76,657 ms. O menu já estava fechado. Essas amostras não isolam o custo de alterar o enquadramento do fundo. A captura intermediária durante o movimento mostrou partes de dois quadros. As comparações de imagem usam telas estáveis.

## Menu ilustrado com transparência

A variante **PinPal Luz** usa o fundo enquadrado, uma ilustração vetorial e duas instâncias da mesma luz radial em cores diferentes. Edite os nós `Art/Rose`, `Art/Gold` e `Art/Pins` em `scenes/main_menu.tscn`. O [ajuste de cena](../tests/fixtures/pinpal/lights.patch) e os SVG entram apenas na cópia temporária. O pacote APP1 usa o nome `NPinPalLuz`.

```sh
.venv/bin/python tests/godot_bowling.py --native-app --touch-menu --lights-menu --fix-miss \
    --project-zip build/pinpal-luz/projeto.zip --all build/pinpal-luz
```

O teste na Guition S31 com CelerOS 1.22.0, API 70, comparou duas compilações da mesma cena. A segunda pré-calcula os 33 pesos de mistura e as cores da paleta de cada TextureRect ao desenhá-lo. A imagem passou de 516.044 para 517.068 bytes e a BSS permaneceu em 3.007.260 bytes. O aplicativo registrou zero heap Duktape. Cada número abaixo é uma amostra do tempo de um ciclo APP1 em milissegundos, sem incluir a instalação ou a espera pelo toque.

| Evento | Cálculo por pixel | Valores pré-calculados |
| --- | ---: | ---: |
| Primeiro desenho do menu | 661,5 | 296,1 |
| Abrir créditos | 626,5 | 298,5 |
| Voltar ao menu | 575,8 | 246,5 |
| Entrar na pista | 381,0 | 379,8 |

As três primeiras telas foram idênticas à execução C++ no PC em todos os 614.400 pixels RGB565. A repetição no PC também confirmou 179 quadros iguais entre o desenho parcial e o completo. Para verificar a cor original no editor, compare com o Godot diretamente. A prévia nativa usa as [mesmas restrições de cor](godot-ui.md#transparência-e-cor-no-app1) da placa.

Na partida com o pacote otimizado, o lançamento derrubou cinco pinos e avançou para a segunda rodada. Em duas janelas de aproximadamente três segundos, o laço mediu 5,32 e 4,54 FPS. Na segunda, a média por quadro foi de 84,45 ms no solver, 76,15 ms no desenho 3D e 9,94 ms na composição da interface. A pré-computação do menu já não participa desses quadros.

## PinPal Clube

A opção `--club` combina o menu ilustrado com dois nós [NinePatchRect](godot-ui.md#molduras-com-ninepatchrect). O placar de 416 × 128 e o aviso temporário de 264 × 104 usam a mesma [textura de 96 × 96](../tests/fixtures/nine_patch/club.svg). O [ajuste](../tests/fixtures/pinpal/club.patch) preserva o cálculo de pontos do projeto original. O aviso acompanha o temporizador que já controla o texto. O aplicativo separado na S31 se chama `NPinPalClube`.

```sh
.venv/bin/python tests/godot_bowling.py --native-app --touch-menu --club --fix-miss \
    --project-zip build/pinpal-clube/projeto.zip --all build/pinpal-clube
```

A primeira versão do Clube, com o medidor plano, contém 519.724 bytes de imagem, 4.000 de relocações e 128 de cabeçalho. O arquivo `main.clrn` tem 523.852 bytes, 436 abaixo do teto de 512 KiB. A imagem com BSS requer um bloco contíguo de 3.570.124 bytes. O firmware registrou 126 nós na pista e zero heap Duktape no aplicativo.

Na Guition S31 com CelerOS 1.22.0 e API 70, o menu coincidiu com a execução C++ no PC. Na entrada da pista, o placar também coincidiu, com 20 pixels diferentes no restante da cena. O primeiro lançamento derrubou cinco pinos. A segunda rodada começou com cinco pontos. As capturas remotas durante o movimento misturaram quadros e foram excluídas das comparações. A repetição no PC verificou a igualdade de 179 quadros entre redesenho parcial e completo.

| Janela do primeiro lançamento | FPS | Solver por quadro | Desenho 3D | Interface |
| --- | ---: | ---: | ---: | ---: |
| Antes da contagem | 4,27 | 96,63 ms | 77,89 ms | 9,46 ms |
| Com a contagem | 4,63 | 78,29 ms | 76,97 ms | 9,72 ms |

A execução em Linux usou o Godot e entradas de teclado. A compilação do Windows e o APK de depuração do Android foram exportados, sem teste de execução nesses dois sistemas.

### Medidor de força com nove regiões

Na versão atual, `--club` também aplica o [medidor](../tests/fixtures/pinpal/meter.patch). Edite o nó `UI/ProgressBar` no Godot. A trilha, o preenchimento em gradiente e as marcas têm 180 × 24 cada. O controle estica as imagens até 360 × 24, preservando as extremidades. O valor continua vindo do script do jogo.

No pacote para a S31, a primeira versão com DEFLATE, ainda com a barra plana, reduziu o arquivo de 523.852 para 496.524 bytes. No PC, as dez capturas de replay coincidiram byte por byte com a compilação LZ4. Com o novo medidor, o módulo passou a 499.036 bytes e sobraram 25.252 bytes. O bloco contíguo exigido é de 3.561.004 bytes. O primeiro ciclo de 18 nós levou 516,64 ms na execução final. O valor anterior de 360,27 ms foi medido em outra inicialização, sem isolar o descompactador.

| Primeiro lançamento com o novo medidor | FPS | Solver | Desenho 3D | Interface |
| --- | ---: | ---: | ---: | ---: |
| Antes de reusar as coordenadas das colunas | 4,30 | 92,34 ms | 77,19 ms | 11,95 ms |
| Com reuso e descarte de pixels transparentes | 4,51 | 89,43 ms | 76,93 ms | 10,37 ms |

As duas janelas de carga alta foram obtidas com um toque de 1.100 ms. A quantidade de passos e o tempo do solver variaram. Os dados não isolam um ganho de FPS. O primeiro lançamento derrubou cinco pinos nas duas execuções. O medidor cheio, o menu, a pista e o placar da segunda rodada coincidiram nas capturas estáveis da placa antes e depois da otimização. Com o pacote final, o replay no PC também confirmou os 179 quadros completos e parciais.

### PinPal Clube com índice convexo

Com o [índice e o filtro de triângulos](godot-physics.md#suporte-convexo-e-sensores-no-app1), os dez pinos compartilham uma tabela de 1.438 bytes. As 96 células contêm em média 6,46 candidatos por direção, de um total de 112 vértices. A malha de colisão permanece inteira. O pacote jogável com os controles de toque suavizados contém um `main.clrn` de 502.396 bytes. A folga é de 21.892 bytes. O carregamento exige 3.564.364 bytes contíguos para a imagem e a BSS.

Para medir o custo das duas otimizações juntas, mantenha as mesmas opções nas duas exportações. O diagnóstico inclui contadores extras em `world.cpp`. O jogo interativo usa o perfil de tempo por quadro.

```sh
C3D_HULL_INDEX=0 .venv/bin/python tests/godot_bowling.py --native-app --touch-menu --club --fix-miss \
    --s31-replay build/clube/antes.zip
C3D_HULL_INDEX=1 .venv/bin/python tests/godot_bowling.py --native-app --touch-menu --club --fix-miss \
    --s31-replay build/clube/depois.zip --project-zip build/clube/projeto.zip --all build/clube
```

Siga a [coleta na placa](#medir-a-física-com-entradas-fixas) e guarde as linhas `BULLET k=` junto com as linhas `REPLAY k=`. As iterações estão incluídas nas restrições e ambas as fases integram a física. Os tempos abaixo são acumulados de uma execução de cada pacote na mesma Guition S31, API 70, com 560 passos. As assinaturas dos corpos e da tela RGB565 coincidiram nos oito blocos. Houve 8.842 linhas de contato, 31.702.824 pixels enviados e cinco pinos derrubados em cada execução.

| Etapa | Sem índice | Com índice e filtro |
| --- | ---: | ---: |
| Detecção de colisões | 3.299,10 ms | 2.507,55 ms |
| Restrições | 452,15 ms | 447,33 ms |
| Física completa | 3.882,83 ms | 3.084,39 ms |
| Desenho 3D | 3.952,36 ms | 3.962,82 ms |
| Interface | 553,47 ms | 555,08 ms |
| Total do módulo | 9.396,77 ms | 8.622,31 ms |

O tempo de física caiu 20,56% e o total do módulo caiu 8,24%. As duas versões executam C++ nativo e têm o mesmo desenho dos controles. O ensaio não isola o custo do Duktape nem mede o ganho de FPS.

Na partida interativa, a S31 registrou 126 nós na pista e heap Duktape do aplicativo igual a zero. Com o toque de 1.100 ms, o primeiro lançamento derrubou cinco pinos. A janela de 15 quadros mediu 4,86 FPS, 66,87 ms de física, 77,00 ms de desenho 3D e 10,72 ms de interface por quadro. Na segunda jogada, o medidor encheu e o jogo avançou para a segunda rodada com cinco pontos.

O executável Linux e o APK de depuração no emulador Android 36.1 com Vulkan chegaram a sete pontos no primeiro lançamento. O emulador registrou uma espera gráfica acima do limite durante a execução e prosseguiu até a pontuação. Os tempos de entrada e o motor de física diferem da S31. A comparação determinística acima cobre apenas as duas compilações para a placa. O executável Windows foi exportado sem teste de execução.

### Comparação de iluminação e da arte do menu

Medição na Guition S31 com CelerOS 1.22.0, API 70, sem heap Duktape do aplicativo. O pacote de jogo com a interface Clube, a iluminação e a amostragem bilinear tem `main.clrn` de 507.820 bytes. O firmware carrega uma imagem de 503.692 bytes e reserva 3.099.356 bytes de BSS. A versão de diagnóstico é um pacote separado.

Na pista há oito luzes e onze objetos que podem projetar sombras de contato. A subdivisão dos retângulos grandes acrescentou 128 triângulos visuais após a redução de detalhes. A avaliação das luzes por vértice, o reflexo da fonte dominante e o mapeamento tonal aproximam o aspecto da cena original. Persistem diferenças nos reflexos, na sombra da bola e na definição das texturas. As referências para o tratamento do cone e das cores são o [armazenamento das luzes](https://github.com/godotengine/godot/blob/master/servers/rendering/renderer_rd/storage_rd/light_storage.cpp), a [iluminação direta](https://github.com/godotengine/godot/blob/master/servers/rendering/renderer_rd/shaders/scene_forward_lights_inc.glsl) e as [curvas tonais](https://github.com/godotengine/godot/blob/master/servers/rendering/renderer_rd/shaders/effects/tonemap.glsl) do Godot.

Para comparar com o executável Linux em 1024 × 576, remova 12 linhas de cada borda horizontal do quadro da S31. Na pista, exclua 104 colunas de cada lado e o retângulo superior esquerdo de 300 × 100 para evitar os controles. No menu, considere a ilustração a partir da coluna 464. O erro é a média das diferenças absolutas dos três canais RGB em uma escala de 0 a 255. São duas vistas fixas do PinPal.

| Recorte | Anterior | Atual |
| --- | ---: | ---: |
| Ilustração do menu | 5,77 | 4,40 |
| Pista inicial | 43,69 | 20,37 |

O primeiro `tick_us` do menu passou de 370,1 ms com vizinho mais próximo para 814,3 ms com quatro leituras por pixel. A versão com duas linhas em cache levou 497,8 ms e produziu a mesma captura RGB565 da primeira implementação bilinear. Os tempos são amostras individuais.

A reprodução de 73 quadros preservou os oito resumos do estado físico ao longo de 560 passos e as 8.842 linhas de contato. A imagem mudou, por isso a verificação de igualdade visual de `compare_pinpal.py` não se aplica entre esses dois pacotes.

| Tempo acumulado na S31 | Antes | Com iluminação e filtro |
| --- | ---: | ---: |
| Física | 3.084,39 ms | 3.093,27 ms |
| Desenho 3D | 3.962,82 ms | 4.100,21 ms |
| Interface | 555,08 ms | 555,04 ms |
| Total do módulo | 8.622,31 ms | 8.734,34 ms |

Na partida interativa, a janela de 15 quadros durante a jogada marcou 4,93 FPS. Por quadro, foram 78,12 ms de desenho 3D, 62,28 ms de física e 10,67 ms de interface. A partida avançou para a segunda rodada com cinco pontos. O tempo total do módulo no replay aumentou 1,30% em relação à medição anterior.

### Geometria e pintura com a interface final

Repetimos a medição com a mesma [tipografia](godot-ui.md#sombra-e-espaçamento-de-label) nos dois pacotes. A quebra manual das instruções alterou o menu e, portanto, o resumo acumulado de imagem desde o primeiro quadro. Para isolar o custo do desenho, compilamos os dois módulos com os mesmos scripts, cena, física, interface e opções. Apenas o rasterizador mudou. A ordem na Guition S31 foi anterior, otimizado, otimizado, anterior. Cada valor é a média de duas execuções de 73 quadros.

| Tempo acumulado | Anterior | Otimizado | Variação |
| --- | ---: | ---: | ---: |
| Física | 3.075,53 ms | 3.080,52 ms | +0,16% |
| Desenho 3D | 4.106,65 ms | 3.466,34 ms | −15,59% |
| Interface | 555,90 ms | 559,48 ms | +0,64% |
| Total do módulo | 8.724,19 ms | 8.094,06 ms | −7,22% |

Os oito resumos acumulados de RGB565 e de estado físico coincidiram nas duas comparações. Em cada reprodução houve 560 passos, 8.842 linhas de contato, 31.702.824 pixels enviados e cinco pinos derrubados. O tempo do módulo exclui a leitura dos pixels para a verificação. O teste no PC também comparou os 179 quadros com redesenho parcial e completo.

Com [pintura rápida](godot-native-app.md), a C3D evita percorrer faixas inteiras fora das bordas laterais, separa a interpolação de texturas do laço de cores sólidas e compara profundidade na palavra que contém o pixel. A profundidade igual continua aceitando a última cor. Em um ensaio separado com contadores, o número de referências de triângulos nas faixas caiu de 674.000 para 490.725. O [teste das bordas](../tests/strip_bounds.cpp) cobre faixas de quatro e oito linhas, inclinações extremas, arredondamento e empates no teste de profundidade.

O pacote jogável tem 512.908 bytes de CLRN e 11.380 bytes livres até o limite. Na partida por toque, o aplicativo abriu 126 nós na pista, sem heap Duktape. A janela de 16 quadros durante o primeiro lançamento marcou 5,26 FPS, com 65,43 ms por quadro de desenho 3D, 63,73 ms de física e 10,69 ms de interface. A segunda rodada começou com cinco pontos. A amostra interativa inclui custos da plataforma e não é uma conversão do tempo do replay em FPS.

O mesmo projeto exportado para Linux marcou sete pontos. No emulador Android 36.1 com Vulkan e SwiftShader, o primeiro lançamento derrubou dez pinos e o script concedeu 30 pontos. As entradas, o tempo de pressão e os motores de física diferem entre os testes. O executável Windows foi gerado sem teste de execução.
