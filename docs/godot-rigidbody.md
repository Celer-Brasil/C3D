# RigidBody Character 3D na Guition S31

O [projeto oficial do Godot](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/rigidbody_character) usa um personagem com corpo rígido, uma sonda de chão, plataformas móveis, câmera de acompanhamento e cubos gerados durante a partida. O [teste](../tests/godot_rigidbody.py) confere os arquivos da [revisão fixa](../tests/fixtures/rigid_character/files.json) e opera em uma cópia temporária. Os scripts originais permanecem intactos.

## Reproduzir

Configure o [perfil APP1](godot-native-app.md), o [Bullet](godot-physics.md) e os [destinos de exportação](godot-projects.md). O primeiro comando baixa os arquivos necessários, compila o módulo e compara a execução no PC. O segundo também cria o ZIP, os executáveis Linux e Windows, o APK de teste, a licença e o relatório JSON. Para usar um checkout local adicione `--local /caminho/godot-demo-projects`.

```sh
.venv/bin/python tests/godot_rigidbody.py
.venv/bin/python tests/godot_rigidbody.py --all build/rigid-game
```

O jogo solicita 120 passos de física por segundo. Para repetir as opções da S31 em um checkout já importado, use o comando abaixo. A opção de salto combinado permite avançar e saltar com um dedo.

```sh
C3D_APP_INSTANCES=16 C3D_APP_RECYCLE=1 C3D_APP_DESPAWN_Y=-10 \
C3D_APP_BULLET_KIB=640 C3D_APP_MAX_STEPS=18 C3D_APP_SCALE=4 C3D_APP_OPT=3 C3D_PROFILE=1 \
.venv/bin/python platforms/godot/export.py /caminho/3d/rigidbody_character \
  --native-app --touch 'move_left,move_right,move_forward:move_back,jump,move_forward+jump,reset_position' \
  --zip build/rigid.zip
```

## Instâncias e fidelidade

Para terrenos divididos em setores, a C3D reserva parte do limite de 5.000 triângulos antes de reduzir as malhas permanentes. Nesta fase sem esqueleto, o limite inicial das malhas permanentes é de 2.500 triângulos. A subdivisão para iluminação segue o mesmo limite. Antes do ajuste, as malhas usavam 4.372 triângulos e o terreno precisava de pelo menos 1.432. O exportador passou a gerar 1.366 triângulos permanentes, seis setores e alcance mínimo de 32 m. As 254 formas de colisão foram mantidas.

Com essa distribuição, o replay no PC mediu desvio máximo de posição de 5,31 mm, arredondado para cima, e de velocidade de 0,006241 m/s. As três modalidades de desenho coincidiram nos 801 quadros. O módulo para S31 ocupou 499.480 bytes. As medições físicas abaixo são de versões anteriores.

O módulo reserva posições de corpo e malha para cenas com um único RigidBody3D na raiz, sem outros corpos nem câmera interna. A reserva padrão é de 16 instâncias por cena e precisa caber nos limites totais de 256 corpos e 32 malhas. Na configuração padrão, esgotar a reserva produz o erro 86. Este teste habilita duas exceções explícitas na S31. Remove instâncias que caem abaixo de Y = −10 m e recicla a mais antiga se faltar espaço. O jogo original mantém a criação indefinida. As partidas longas podem divergir.

Nos primeiros 4,5 segundos, o teste compara 13 amostras da simulação Godot/Jolt com o C++/Bullet no PC a 120 e 10 quadros por segundo. O maior desvio de posição foi de 6,77 mm e o de velocidade vertical foi de 0,00625 m/s ou menos. A detecção de chão e a contagem de instâncias coincidiram nas amostras. A execução longa de 80 segundos no PC criou 40 cubos e atingiu 16 simultâneos. Este teste de duração verifica a reserva e a remoção.

## Validação da sonda e da interface

O caminho nativo de `is_colliding()` pode reutilizar uma resposta positiva de uma sonda que atingiu um corpo estático. A identidade da sonda, sua transformação, o alvo e a pose do corpo pai precisam coincidir. Mover o chão, alterar suas formas ou abrir outra cena invalida o resultado. A ausência de contato e os contatos com objetos móveis exigem nova consulta. O teste desativa a sonda, desloca a sonda e seu pai, retira o piso, coloca o elevador sob o personagem e retira o elevador.

O replay longo compara o desenho completo, a atualização parcial e a atualização parcial com uma segunda thread. Com um SDK que suporta JOB1, o teste recusa uma em cada cinco solicitações e confere se as demais terminaram. Com um SDK antigo, a terceira execução usa o caminho sequencial e informa a limitação. O teste verifica os pixels do painel simulado contra o framebuffer e compara as somas de verificação RGB565 dos 801 quadros entre os modos. Com `C3D_AOT_SEED=59` e fator 4, o painel recebeu 10 quadros completos, 149 parciais e manteve os pixels nos outros 642 ciclos.

## Medição inicial na placa

O módulo medido na S31 com CelerOS 1.22.0 iniciou com 29 nós, três scripts, 11 funções compiladas e heap Duktape do aplicativo igual a zero. O salto combinado elevou a coordenada Y observada de 1,850 para 3,257 m. O reset retornou ao chão. A cena foi desenhada em 256 × 150 e os controles em 1024 × 600.

| Cubos ativos | FPS observados | Passos físicos/s observados |
| --- | ---: | ---: |
| 1 | 9,15 | 121,56 |
| 16, quatro janelas | 5,84 a 6,53 | 105,12 a 117,60 |

As janelas curtas permitem pequenas oscilações. Com 16 cubos a mediana foi de 6,23 FPS. Por quadro, as medianas aproximadas foram 46,1 ms no desenho, 31,6 ms no solver e 30,2 ms na sincronização. A simulação começa a atrasar sob carga. Esses valores não isolam o custo do Duktape. Para medir o ganho de compilação é preciso igualar a cena, a resolução, o relógio, a entrada e o número de corpos entre os dois perfis.

O executável Linux e o APK no emulador Android foram abertos e receberam comandos de movimento e salto. O executável Windows foi exportado e teve o cabeçalho conferido, sem execução.

## Comparação com 16 cubos na S31

Usei `C3D_AOT_SEED=59` na comparação. Os dois módulos executaram a mesma cena, com o mesmo limite de 18 passos por quadro, a mesma escala 4 e a mesma reserva de 1.536 KiB para o Bullet. Após cerca de 70 s sem entrada, alternei os dois botões laterais 12 vezes por lado, por 600 ms em cada toque. Removi janelas duplicadas e a primeira janela de transição. A tabela usa medianas de janelas de aproximadamente três segundos que terminaram com 16 cubos. O tempo real dos toques e a trajetória podem variar entre as rodadas.

| Entrada | Versão | Janelas | Ciclos/s | Pedidos de apresentação/s | Passos físicos/s | Desenho 3D por ciclo |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Sem toque | Inicial | 6 | 6,10 | 6,10 | 109,83 | 41,78 ms |
| Sem toque | Otimizada | 5 | 21,83 | 5,97 | 119,73 | 24,71 ms |
| Lateral | Inicial | 7 | 6,58 | 6,58 | 117,47 | 39,66 ms |
| Lateral | Otimizada | 8 | 7,97 | 6,72 | 118,11 | 34,17 ms |

O módulo inicial solicitava a tela inteira em todos os ciclos. O novo solicitou 115 atualizações parciais em 325 ciclos sem toque. Com entrada lateral, solicitou 166 atualizações em 210 ciclos, das quais 91 foram parciais. Esses números medem o que o aplicativo pediu ao CelerOS. A taxa física do painel não foi medida.

Com a câmera em movimento, a região alterada aumenta e a sonda volta a consultar o Bullet com frequência. A sincronização por passo caiu de 1.582 para 475 µs sem toque e de 1.274 para 1.180 µs com entrada lateral. A simulação ainda pode atrasar. Na rodada otimizada com movimento, a janela mais lenta ficou em 112,34 passos/s.

### Memória de carga

Após várias trocas de aplicativo, o carregador recusou uma alocação de 3.851.840 bytes para imagem e BSS, mesmo com cerca de 7,7 MB livres no total. O mesmo pacote abriu após reiniciar a placa. A quantidade total livre não garante um bloco contíguo desse tamanho. O teste passou a reservar 768 KiB para o Bullet, considerando os picos observados de cerca de 203 KiB e uma margem para os custos do alocador. Naquela versão, a imagem e a BSS ocupavam 3.065.408 bytes com alinhamento. Essa opção é específica do teste.

A rodada de validação com o ZIP de 768 KiB de reserva, semente livre e 16 cubos chegou a 24,27 ciclos/s e 120,03 passos/s nas medianas de oito janelas sem toque. O log registrou 208.452 bytes de pico de alocação do Bullet e um salto até Y = 3,472 m. Após o comando de retorno, o personagem pousou em Y = 1,850 m. A semente diferente impede atribuir a diferença de cadência à redução da reserva.

Em outra sessão, o carregador só encontrou 3.014.656 bytes contíguos para uma imagem de 3.068.800 bytes. O perfil deste jogo agora reserva 640 KiB. No ensaio abaixo foram 482.644 bytes de imagem e 2.456.756 de BSS, com pico informado pelo Bullet de 208.060 bytes. A margem cobre o caso medido. A fragmentação ainda pode impedir a abertura depois de várias trocas de aplicativo.

## Desenho em dois núcleos

Na Guition S31 com o mesmo firmware de teste 1.22.0, API 70, execute o comando de exportação com `C3D_AOT_SEED=59`. Varie apenas `C3D_APP_JOBS=0` e `C3D_APP_JOBS=1`. Os arquivos CLRN medidos diferiam somente nos bytes 124 a 127. Ambos executavam a lógica e a árvore nativas em C++ com heap Duktape do jogo igual a zero. O mundo continuou em 256 × 150 e a composição em 1024 × 600.

Aguarde 16 cubos ativos. Após cerca de 70 segundos da abertura, alterne 12 pares de toques de 600 ms em (248, 444) e (64, 444). Colete o log a cada 8 segundos na primeira etapa e a cada dois pares na segunda. Agrupe as linhas de perfil pelo mesmo `ms` e descarte repetições e a primeira janela de transição. Cada célula abaixo é a mediana de seis janelas de cerca de três segundos.

| Entrada | Núcleos no desenho | Ciclos/s | Pedidos de tela/s | Física em passos/s | Desenho por ciclo |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sem toque | 1 | 21,56 | 5,46 | 120,08 | 24,64 ms |
| Sem toque | 2 | 32,56 | 7,97 | 120,10 | 15,43 ms |
| Lateral | 1 | 7,63 | 6,68 | 117,63 | 34,63 ms |
| Lateral | 2 | 9,09 | 8,25 | 120,04 | 25,05 ms |

O contador de pedidos por segundo é `fps_x100 / 100 × painted / frames` por janela. Não há medição óptica do painel. O desenho inclui a preparação do mundo, a geometria, a pintura e a ampliação. O custo da interface e o envio ao painel ficam fora desse tempo. A pintura foi dividida em 172 de 172 ciclos com movimento e a ampliação em 143 deles. O jogo pediu 156 atualizações, das quais 102 foram parciais. Os toques são enviados em tempo real. A cadência altera a trajetória e a carga do Bullet, mesmo com a semente fixa. A redução de 27,7% no custo mediano do desenho se refere a esta partida.

Na validação do pacote final com semente livre, a S31 registrou 16 cubos ativos e 119,94 passos/s na mediana de sete janelas sem toque. O painel recebeu 72 pedidos de atualização parcial em 877 ciclos. O salto combinado chegou a Y = 3,477 m nas amostras do log e o retorno à posição inicial terminou no chão em Y = 1,850 m. Essa rodada serve para verificar o pacote distribuído e fica fora da comparação de desempenho.
