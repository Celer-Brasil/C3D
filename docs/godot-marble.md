# Marble3D na C3D

O [Marble3D de Shane Huntoon](https://github.com/Shuntoon/Marble3D_Project_FIles/tree/e206c4100e6d1ebe4606ce92cc4d89a5ad8b10f7) usa licença MIT. A revisão testada contém um menu, duas fases, plataformas móveis, moedas e habilidades. O jogador controla uma esfera com forças e impulsos. A câmera e o sensor de chão consultam a transformação de uma malha filha da esfera.

## Reproduzir

Configure [Godot 4.8, GDNC, Bullet e o SDK da S31](godot-native-app.md). O teste precisa de libmeshoptimizer. Para gerar os quatro pacotes, instale os templates do Godot para Linux, Windows e Android e configure o SDK Android. Execute na raiz do repositório com uma pasta de saída nova.

```sh
.venv/bin/python tests/godot_marble.py build/marble-test --all
```

O [teste](../tests/godot_marble.py) baixa o ZIP da revisão fixa e verifica o SHA-256 antes da extração. Use `--archive arquivo.zip` para reutilizar o download. Sem `--all`, o teste gera apenas o pacote para a S31 e mantém a comparação no PC. A instalação na placa é independente.

Em `packages/`, o ZIP usa APP1, as versões desktop usam os templates de lançamento do Godot e o APK usa o renderizador mobile e a assinatura de depuração. O perfil C3D escolhe modo compacto, escala 4, recursos em microSD e teto de 12.000 triângulos. A cadeia de exportação pode ser usada diretamente em outro diretório de saída.

```sh
C3D_APP_SD_ASSETS=1 C3D_APP_COMPACT=1 C3D_APP_SCALE=4 \
C3D_APP_TRIANGLES=12000 C3D_APP_RASTER_TRIANGLES=12000 \
.venv/bin/python platforms/godot/export.py build/marble-test/game \
  --native-app --all build/marble-export --android-renderer mobile \
  --touch left,right,forward,backward:jump,use_ability,reset,quit
```

## O que o teste verifica

A [referência Godot](../tests/godot_marble_reference.gd) aciona os botões de seleção e mede posição, salto e avanço. O [teste C++](../tests/godot_marble.cpp) usa toques no framebuffer de 1024 × 600, executa com ASan e UBSan, verifica câmera, pausa, retorno ao menu e reinício. Para provocar uma coleta reproduzível, o teste coloca a esfera sobre a moeda. Bullet detecta a entrada na área. O script atualiza o contador e remove a moeda após o temporizador. O teste também acompanha o deslocamento de uma plataforma e o reinício do temporizador quando o tween termina.

Resultados no PC em unidades da cena, com física a 60 Hz. O salto é a subida medida após a entrada, antes do ápice. O avanço é a diferença no eixo Z durante 27 passos. A comparação cobre o trecho inicial de cada fase.

| Fase | Execução | Altura em repouso | Subida | Avanço |
| --- | --- | ---: | ---: | ---: |
| 1 | Godot | 0,571225 | 1,010947 | 0,597340 |
| 1 | APP1 | 0,571014 | 1,012405 | 0,573700 |
| 2 | Godot | 1,389249 | 1,011035 | 0,593237 |
| 2 | APP1 | 1,389252 | 1,011032 | 0,593246 |

## Bancada Guition S31

O pacote de teste inclui três cenas, 18 scripts e 93 funções compiladas. O empacotador contou 58 objetos e 11.634 triângulos após a redução visual. Essa contagem representa a geometria do pacote. O número desenhado varia com a fase e o enquadramento. As formas de colisão são independentes da redução.

O carregador confirmou `app heap Duktape=0` e leu o módulo do microSD. O menu e ambas as fases abriram por toque. A primeira fase registrou dois ticks de 56,9 e 59,6 ms e a segunda registrou um de 62,5 ms após a carga. São amostras individuais. A meta de 46,2 FPS requer um orçamento médio de 21,6 ms por quadro e ainda não foi demonstrada.

O módulo ocupa 513.016 bytes e `assets.bin` ocupa 88.475 bytes. A imagem e a BSS precisam de 4.837.312 bytes contíguos na PSRAM, incluindo alinhamento. A primeira tentativa encontrou um bloco de apenas 3.997.696 bytes. Após reiniciar a placa o mesmo pacote abriu duas vezes.

### Pausa e retomada na S31

A versão com os modos de processamento nativos ocupou 513.912 bytes em `main.clrn` e 88.475 bytes em `assets.bin`. O carregador pediu 4.838.272 bytes contíguos. A S31 voltou a apresentar um bloco máximo de 3.997.696 bytes após outro aplicativo. Reiniciar a placa permitiu abrir o mesmo pacote pelo SD com `app heap Duktape=0`. Os cinco arquivos passaram pela verificação do instalador.

Na primeira fase, a ação de pausa abriu o painel da cena original. Duas capturas completas separadas por mais de um segundo ficaram idênticas. O toque em **Resume** devolveu o controle à fase e **Main Menu** voltou à cena inicial na segunda pausa. O log registrou 124 nós na fase e 169 no menu. Dois ticks da fase levaram 53,06 e 65,26 ms. A medição de FPS sustentado permanece em aberto. As duas fases também passaram pela comparação no PC.

### Reabertura com PSRAM fragmentada

O pacote com suporte a `RAM2` contém um `main.clrn` de 522.520 bytes. A imagem ocupa 518.052 bytes e a BSS, 4.328.976 bytes. No firmware anterior, a S31 recusou a alocação contígua de 4.847.040 bytes quando o maior bloco tinha 2.883.584 bytes e ainda havia mais de 7,7 MB livres. Depois de reiniciar, o mesmo pacote abriu no firmware anterior.

No firmware de teste com [reservas separadas](godot-native-app.md#reservas-separadas-para-jogos-3d), o carregador registrou 1.438.912 bytes para imagem e variáveis, 1.576.960 para quadro e Bullet e 1.835.264 para o renderizador. A maior solicitação caiu 62,1%. O total reservado para esses blocos permaneceu em 4.851.136 bytes, incluindo o quadro. As três execuções usaram o mesmo pacote no microSD, com `app heap Duktape=0`.

| Abertura após o OTA | Maior bloco livre antes de abrir | Resultado por toque |
| --- | ---: | --- |
| 1 | 8.912.896 B | Fase 1, contador de duas moedas |
| 2 | 4.325.376 B | Fase 2, contador de quatro moedas |
| 3 | 4.325.376 B | Menu principal |

A placa ficou ligada entre as três aberturas. A segunda e a terceira ocorreram com um bloco máximo menor que o pedido contíguo. O teste de alocação no PC também cobre o limite de 2.883.584 bytes e a liberação das reservas parciais. O menor bloco máximo efetivamente testado na abertura com o novo firmware foi 4.325.376 bytes.

## Colisão da câmera

O [teste das duas fases](../tests/godot_marble.cpp) verifica se a posição local da câmera acompanha `get_hit_length()` e se o recuo respeita o limite de 1,5 unidade da cena. O [teste isolado do braço](../tests/godot_arm.py) comparou 110 valores entre Godot 4.8 e APP1 no PC. A maior diferença foi de 0,00000605 unidade. Com um obstáculo na borda da imagem, o braço recuou para 2,22656 unidades. Ao estreitar o campo de visão, o comprimento livre passou para 3,89648.

O pacote com essa mudança contém 524.328 bytes em `main.clrn` e 88.475 bytes em `assets.bin`. Em firmware com RAM2, a maior reserva continua em 1.835.264 bytes.

## Compatibilidade e limites

- O Godot 4.8 rejeita três declarações de `class_name` em scripts embutidos neste projeto. O [importador](../platforms/godot/import_compat.py) reconhece o diagnóstico, extrai os scripts ao lado das cenas em uma cópia e repete a importação. A árvore de origem permanece intacta.
- O menu reaproveita quatro objetos que consultam `%LevelManager` sem esse nó presente. A última fase avisa que não há próxima fase. Esses diagnósticos aparecem também no Godot. O teste mantém os registros.
- Cada cena tem uma câmera em perspectiva. O [SpringArm3D](godot-native-app.md#springarm3d) varre a pirâmide da câmera e acompanha mudanças no campo de visão. O arrasto do primeiro toque fornece deslocamento relativo. Os botões de direção são digitais.
- O exportador usa as operações CSG resolvidas pelo Godot. As malhas estáticas e as colisões são geradas durante a exportação. Em plataformas móveis a colisão CSG aceita uma caixa simples com a mesma camada e máscara do corpo. Alterações de geometria CSG em tempo de execução ficam fora do teste.
- As cenas compartilham configurações de ambiente compatíveis. As animações 3D de posição e rotação são convertidas em trilhas da C3D. A interpolação angular pode diferir da interpolação de quatérnios do Godot.
- O compilador aceita sinais por nome constante, espera direta por `get_tree().create_timer(t, process_always, process_in_physics).timeout` com até três argumentos e por `tween.finished` fora de laços. O executor tem oito esperas simultâneas e até 96 valores por espera. Durante a pausa, a simulação para. Os nós e tweens seguem os [modos de processamento](godot-native-app.md#pausa-e-processamento).

