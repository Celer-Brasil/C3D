# Patrol e Sentinel

Os dois testes ampliam [Pilot](godot-platformer.md) com a cena, o modelo e o script dos quatro inimigos do [Platformer 3D](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/platformer). O [teste](../tests/godot_patrol.py) verifica cada arquivo pela identificação do objeto Git. O projeto editável preserva a licença MIT.

Com as [ferramentas APP1](godot-native-app.md), libmeshoptimizer e os templates do Godot, execute na raiz da C3D.

```sh
.venv/bin/python tests/godot_patrol.py --all build/patrol
```

Use `--local /caminho/godot-demo-projects` para trabalhar com uma cópia local da revisão indicada. Sem `--all`, o teste compila e valida o aplicativo da S31 e o executável instrumentado para PC em diretórios temporários. Com `--all`, cada rota também fornece um ZIP com o projeto editável, Linux, Windows, APK de teste, ZIP da S31, amostras e SHA-256 do módulo em JSON, capturas PNG e quadros RGB565 em ordem de bytes big-endian, com 1024 × 600 pixels.

| Rota | Posições | Contador |
| --- | --- | --- |
| `--route patrol` | Quatro inimigos nas coordenadas originais | Painel fixo de Pilot com fonte, borda e ícone |
| `--route attack` | Primeiro inimigo perto da saída, demais nas coordenadas originais | Cinco Label3D originais presos ao personagem |

O aplicativo da segunda rota se chama Sentinel. Use a seta para cima para avançar, a mira para disparar e a seta dupla para saltar em movimento. A seta curva repõe o personagem. Os dois testes usam a grade de 2.921 células, o jogador, a câmera e os disparos de Pilot. A cena ainda tem duas moedas de teste, redução visual das malhas e controles de toque adaptados. A iluminação, as 73 moedas e a interface de toque do projeto completo continuam fora do ensaio.

## Comparação com Godot 4.8

O teste executa a cena original da rota no Godot e o C++ gerado no PC com ASan e UBSan. Simula a 120 Hz e amostra a cada cinco passos. O ensaio de patrulha registra os quatro corpos em 101 instantes. O de combate avança no passo 20 e dispara no 50.

| Observação | Godot | APP1 no PC |
| --- | ---: | ---: |
| Primeiro impacto, liberação da rotação e mudança de camada | 60 | 60 |
| Início de extra/explode | 135 | 135 |
| Malha oculta | 140 | 135 |
| Remoção de Enemy1 | 260 | 255 |

O maior desvio de posição antes do impacto foi 1,1 cm. Após o choque, o desvio máximo entre Bullet e Jolt caiu de 6,06 m para 5,04 m com o cálculo automático do centro de massa. Na primeira colisão, Jolt informa dois contatos com o projétil e Bullet informa um. O script escolhe a normal do primeiro contato para definir o giro. A comparação valida a ordem dos eventos e tolera uma amostra de diferença. Na patrulha sem disparos, os maiores desvios foram 1,3 cm, 22,7 cm, 82,7 cm e 1,12 m na ordem dos inimigos. As trajetórias completas permitem examinar as mudanças de direção perto das bordas.

### Centro de massa de corpos compostos

O APP1 pondera os centros locais por volume para caixas, esferas, cápsulas e cilindros de um RigidBody3D. O cálculo considera as formas habilitadas e é refeito quando a máscara muda. Um centro personalizado tem precedência. Corpos que incluem uma malha convexa ativa continuam usando a origem no modo automático. O tensor de inércia continua sendo aproximado pelo Bullet.

O replay de Patrol compara a leitura nativa com `PhysicsDirectBodyState3D.center_of_mass_local` do Godot, com tolerância de 0,02 mm. Com as cinco formas, o centro na C3D é (−0,05875, 0,83884, 0,24753) m. Ao desligar Sphere1, passa a (−0,10168, 0,90974, 0,23320) m. Ao religá-la, volta ao valor inicial.

## Implementação na S31

* O módulo APP1 compila cinco scripts. O estado de PhysicsDirectBodyState3D só vale durante a chamada a `_integrate_forces`. Estão disponíveis o passo, a velocidade linear, a alteração das velocidades linear e angular, a contagem de contatos, o objeto e a normal do contato. O perfil respeita a opção estática `custom_integrator`.
* O AnimationPlayer usa amostras de poses compartilhadas pelos inimigos. A fila encadeia impacto e explosão. A trilha de método chama `_die()` e o script pede a remoção do nó.
* A rajada de CPUParticles3D usa até 64 partículas simultâneas, PlaneMesh, StandardMaterial3D e emissão pontual, no volume ou na superfície da esfera. A máscara de intensidade tem 16 × 16 amostras. O APP1 amostra o tamanho e a cor em 17 instantes e varia a duração de cada partícula segundo `lifetime_randomness`. Para aplicar `color_ramp`, ative `vertex_color_use_as_albedo` no material. É uma aproximação em tela sem oclusão pela geometria. O perfil APP1 permanece sem áudio.
* A compactação de malhas grandes usa diferenças de 16 bits antes do DEFLATE quando a economia supera 512 bytes. A reconstrução acontece no próprio bloco de destino. O modelo de Patrol passou de 516.384 para 45.074 bytes armazenados. A redução de triângulos acontece antes da compactação e preserva as colisões.

## Validação física

Na Guition S31 com CelerOS 1.22.0, o primeiro carregamento falhou ao anexar uma forma ao quinto slot de corpo. A grade tem 1.058 formas agrupadas. O compilador agora informa essa contagem ao criar a forma composta estática. Assim Bullet reserva a tabela de filhos uma vez. Com a reserva, as duas cenas cabem no perfil de 1.312 KiB para Bullet. A liberação de um inimigo pelo GDScript também remove seu corpo do mundo e invalida as consultas em cache.

Antes do ajuste de visibilidade por setor, Sentinel ocupou 478.304 bytes no arquivo CLRN e 4.048.364 bytes no bloco contíguo. A placa carregou 100 nós com heap Duktape do aplicativo igual a zero. Um toque de avanço e outro de tiro levaram o personagem de −9,498 m a −8,503 m no eixo X. A captura mostra uma moeda no contador original. O registro da placa passou por quatro corpos rígidos, cinco com o projétil, quatro durante a queda do inimigo e três depois da remoção. O número de corpos com rotação livre passou de zero para dois, depois um e zero.

Em duas janelas com o personagem parado, a placa entregou 2,92 e 3,13 FPS. O passo de física continua configurado em 1/120 s. Com até 16 passos por quadro a placa conseguiu efetivamente 46,73 e 50,14 passos por segundo, portanto há câmera lenta. O solver consumiu 148 a 152 ms por quadro, a sincronização incluindo consultas levou 48 a 57 ms e o desenho 35 a 36 ms. Houve uma janela de 3,64 FPS após a eliminação de um inimigo.

Os dois executáveis Linux abriram por 240 quadros com saída ALSA nula. O driver fictício de áudio, usado com `--headless`, deixou quatro reproduções de robot_walk.wav pendentes ao encerrar Sentinel. O teste diferencial silencia os sons das duas cenas. Ambos os APKs abriram no emulador Android API 36.1. A coleta por toque foi conferida em Sentinel. Os executáveis Windows foram gerados sem execução local.


## Visibilidade por setor

Com uma grade grande, o rasterizador seleciona apenas parte dos setores a cada quadro. O APP1 associa os esqueletos de corpos rígidos ao centro de setor mais próximo e aplica a mesma condição de distância usada para o terreno. Isso evita exibir inimigos ao longe sobre regiões que já desapareceram. A associação é aproximada perto das bordas. O jogador com CharacterBody3D fica fora desse filtro. Os quatro inimigos continuam na simulação mesmo quando somem da tela.

O ensaio nativo verifica a visibilidade do jogador, dos três inimigos distantes e do inimigo próximo na rota de combate. Depois da alteração os registros de posição e eventos das duas rotas permaneceram idênticos.

## Repetição na placa com o filtro de visibilidade

Os dois pacotes foram reinstalados e executados. A verificação do instalador cobriu os quatro arquivos de cada app. O hash do módulo dos testes no PC coincidiu com o do arquivo enviado à S31.

| Pacote | Tamanho de main.clrn | Bloco contíguo | Nós na abertura | Heap Duktape do app |
| --- | ---: | ---: | ---: | ---: |
| Patrol | 476.620 B | 4.019.548 B | 104 | 0 B |
| Sentinel | 478.576 B | 4.048.652 B | 100 | 0 B |

Na rota Patrol, o personagem parou em (−7,190, −3,999, 3,933) m nas duas medições. Nas últimas três janelas, o desenho caiu de 28,5–28,7 para 17,6–17,7 ms por quadro. O total passou de 2,89–2,98 para 3,23–3,47 FPS. O solver consumiu 140–160 ms por quadro nessas novas janelas. O teste inclui apenas uma execução por variante e os inimigos continuam se movendo, portanto o ganho depende da câmera e da cena.

Em Sentinel, a contagem de corpos repetiu a sequência 4, 5, 4, 3. A placa entregou 2,84 e 2,96 FPS durante o combate e 3,89 FPS na primeira janela após a eliminação. Os tempos de simulação e os de exibição permanecem diferentes. O campo `draw` mede o desenho 3D e o campo `ui` mede a interface.

### Árvore de colisões da grade

O exportador nativo reaproveita o último volume transformado em cada travessia de duas formas compostas do Bullet. A validade termina na própria travessia. Para grades estáticas com 64 a 16.384 formas, [grid_tree.h](../platforms/godot/dynamics/grid_tree.h) reorganiza as subárvores depois de anexar todas as formas. Preserva as quatro primeiras divisões, a ordem das folhas e os índices dos filhos. O armazenamento temporário para 1.058 formas na S31 consome 8.464 bytes, liberados ao final da construção.

Na versão atual, cada divisão considera quanto espaço as caixas dos dois grupos cobrem. Para estimar a chance de sobreposição com um objeto de 1 m de lado, a C3D soma 1 m a cada dimensão de cada caixa e multiplica o volume resultante pela quantidade de formas do grupo. Escolhe o corte de menor soma, com pelo menos 20% das formas de cada lado e até 16 divisões abaixo das quatro preservadas. A unidade de referência só participa da escolha do corte. Os limites usados nas colisões permanecem exatos. As caixas temporárias usam os próprios nós internos antes de reconstruí-los. A [comparação em Archipel](godot-archipel.md#divisão-espacial-do-gridmap) isola a mudança sobre o algoritmo de metades da tabela histórica abaixo.

```sh
.venv/bin/python tests/godot_grid_tree.py
.venv/bin/python tests/godot_gridmap.py
.venv/bin/python tests/godot_patrol.py
```

A tabela usa a mediana das três últimas janelas completas de cerca de três segundos antes do toque em Patrol, no mesmo ponto de partida, com quatro inimigos e a câmera parada. Os valores de tempo são milissegundos por quadro. O tempo de colisão faz parte do passo do Bullet. As consultas estão na sincronização. Para instrumentar, passe `profile_steps=True` a `spatial.link` e confira as linhas `APP1 bullet`, `APP1 split` e `APP1 fps_x100`.

| Versão | FPS | Passos/s | Bullet | Colisão | Consultas | UI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Referência | 3,82 | 61,20 | 130,89 | 121,52 | 35,20 | 3,88 |
| Volume reutilizado | 5,38 | 86,15 | 49,29 | 38,37 | 36,64 | 3,88 |
| Volume e árvore balanceada | 6,01 | 96,17 | 40,77 | 30,04 | 27,95 | 3,89 |

O ganho de 57% compara as versões nativas da C3D. A simulação ainda fica abaixo dos 120 passos por segundo. Depois de um toque de 715 ms, o personagem da última execução avançou mais. A posição final foi −6,267 m em X, contra −7,190 m nas outras duas versões. Por isso, a tabela considera só as janelas antes do toque.

No replay por passos, as posições amostradas dos quatro inimigos em Patrol e do alvo em Sentinel coincidiram com a C3D anterior. Os três quadros de controle de cada rota foram idênticos. Essa medição antecede a correção do centro de massa. Naquele teste, o desvio chegou a 1,12 m na patrulha e 6,06 m após o impacto. O tiro atinge o alvo no passo 60 nos dois motores. Na S31, os pacotes sem instrumentação abriram com 104 e 100 nós, respectivamente, e heap Duktape de aplicativo igual a zero. A coleta atualizou o contador e o disparo em Sentinel levou a contagem de corpos rígidos de quatro para cinco e depois três.
