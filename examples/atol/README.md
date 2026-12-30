# Atol

Parta do Farol, prepare a lancha nas ilhas e recolha os cinco cristais dourados. Volte ao Farol com a carga e o Pulso III para ganhar o título **Mestre do Atol**. É possível entregar os cristais antes de concluir as melhorias e continuar a exploração.

![Atol na prévia C3D](../../docs/images/atol.png)

## Como jogar

Na S31, arraste em qualquer ponto para andar ou pilotar. Solte para frear. Um toque curto executa a ação indicada no canto inferior esquerdo. Use dois dedos para sair. No Godot use **WASD** ou as **setas** e pressione **E** ou **espaço** para interagir.

O radar marca a lancha em branco, os cristais em amarelo, as minas em vermelho e os portos em turquesa. A bússola aponta para o cristal mais próximo. Aproxime-se das boias e toque para desembarcar. A lancha fica ancorada onde você parou. Cada desembarque repara o casco e restaura os três escudos. Volte ao píer na parte de baixo da praia para embarcar.

Dois **siris** patrulham cada praia. Quando aparecer **Desvie!**, saia da linha de ataque ou dê um toque a menos de 1,9 m do siri. O golpe também funciona enquanto você coleta materiais. Ele atordoa o siri por 1,5 s ou por 2,8 s com o machado. Uma investida tira um escudo e dá 1,6 s de proteção. Os escudos que sobrarem protegem a lancha na volta.

### Vento e temporal

Leia o painel abaixo dos escudos. A direção indica **para onde** o vento empurra o barco. Ao soltar o leme, a lancha freia, mas ainda deriva em alto-mar. O declive da água é calculado em quatro pontos de cada barco. Compense as rajadas no leme e aproxime-se do alvo antes de disparar contra o vento.

Cada saída começa com brisa. O ciclo dura cerca de 15,7 s. No pico do temporal as ondas crescem 83%, a aceleração do leme cai 23% e a recarga do canhão aumenta de 0,74 para 0,82 s. Ao disparar, a inclinação da água muda a elevação e a direção inicial da bala. O vento no instante do tiro desvia a trajetória, e uma crista pode interceptar o projétil.

### Dia e noite

O dia dura **40 segundos**. O pôr do sol começa logo após a partida, a noite se completa aos 12 s e o amanhecer vai de 20 a 31 s. O relógio continua ao desembarcar e voltar ao barco. A lanterna acompanha a lancha no mar e o marujo em terra.

![Marujo e lanterna no Farol à noite](../../docs/images/atol-noite.png)

A direção das sombras muda com a hora. A lancha e os corsários projetam reflexos que acompanham o balanço dos cascos e se quebram na água. Em terra, observe a sombra do marujo e dos siris na areia.

### Como escapar de um raio

Quando aparecer o aviso laranja, saia do círculo de **2 metros de raio** antes que o anel interno se feche. Você tem **1,15 segundo**. O alvo fica no ponto em que você estava quando o aviso começou.

![Área de impacto durante o combate](../../docs/images/atol-aviso.png)

No mar, um acerto consome um escudo. Sem escudos, a lancha perde um ponto de casco. A proteção após um impacto e as zonas de desembarque também protegem contra os raios. Tente atrair corsários para o círculo. A descarga tira um ponto de casco deles, interrompe a salva e rende ferro se o barco afundar. Minas ficam paralisadas por 4 s.

Na praia, procure abrigo a menos de 1,9 m da oficina. Fora dela, a descarga pode tirar um escudo e atordoar siris por 2,8 s. Mudar de cena cancela o aviso anterior.

![Descarga durante a navegação](../../docs/images/atol-raio.png)

### Combate naval

![Combate durante o temporal na prévia C3D](../../docs/images/atol-combate.png)

As velas vermelhas e os pontos laranja no radar indicam três corsários. Cada um patrulha uma rota e segue os pontos de uma rede de 30 cruzamentos com A*. Ao detectar a lancha a menos de 17 m, eles estimam onde ela estará. Dois tentam cercá-la pelos lados e o terceiro corta a proa. Eles desviam de balas que se aproximam, abrem distância quando avariados e voltam à patrulha após perder contato a 26 m. A rede é fixa e as manobras finais usam direção local. Um barco preso tenta mudar de rumo e recalcular o caminho.

Fora dos portos, toque em **Disparar canhao** para atirar no inimigo mais próximo a menos de 10 m. Quando aparecer **Desvie!**, mude de direção. Os corsários travam a mira 0,72 s antes de disparar e podem atirar juntos. Cada um aguenta dois acertos. Afundar um deles rende um ferro e o retira de combate pelo resto da partida.

**Casco e reboque.** Os três escudos absorvem tiros e impactos de minas. Depois disso, cada acerto tira um dos cinco pontos de casco. Barcos que se tocam empurram um ao outro, e uma batida forte da lancha contra um corsário danifica ambos mesmo com escudos. Com dois pontos ou menos, a velocidade máxima cai 22%. A zero, o reboque leva 2,4 s e traz a lancha ao último cais com casco reparado e dois escudos. Custa uma madeira se houver alguma a bordo. Nos portos você fica protegido.

### Exploração a pé

![Desembarque no Farol](../../docs/images/atol-praia.png)

1. No **Farol**, pegue a lenha à esquerda e os seixos à direita. Leve-os à oficina de toldo listrado. Faça uma ferramenta por toque.
2. Use o machado nas palmeiras do alto à esquerda e a picareta nas rochas do alto à direita. As ferramentas são equipadas automaticamente. Os materiais reaparecem depois de 8 ou 10 segundos.
3. Instale o motor e volte ao píer. O **Bosque**, a oeste, rende oito madeiras por corte. Na **Pedreira**, a sudeste, a picareta extrai também dois ferros. Os três portos compartilham a disposição da praia, com marcos e recursos locais.
4. As minas patrulham os canais e perseguem a lancha. Em alto-mar, o toque com Pulso III repele e atordoa minas a menos de 11 m. A recarga leva seis segundos.

| Receita na ordem da oficina | Custo | Efeito |
| --- | --- | --- |
| Machado | 2 madeiras e 1 pedra | Cortar palmeiras |
| Picareta | 1 madeira e 2 pedras | Minerar pedra e ferro |
| Motor II | 4 madeiras e 3 pedras | Velocidade de 7,5 para 10,5 m/s e mais aceleração |
| Pulso III | 3 madeiras e 2 ferros | Defesa ativa contra minas |

O [Autoload](expedicao.gd) mantém carga, ferramentas, cristais e ancoragem **durante a partida**. Sair do aplicativo reinicia a viagem. As minas, os siris e os depósitos de recursos reiniciam quando a cena é carregada.

## Exportar e testar

Abra [project.godot](project.godot) no Godot 4.8 e use F5. As cenas [Atol](atol.tscn) e [Praia](praia.tscn) usam GDScript e recursos nativos do Godot. O jogo não depende do addon. A tag de projeto `game` seleciona a categoria de jogos no CelerOS.

Na raiz do repositório, após [preparar o ambiente](../godot/README.md#experimentar-no-linux), execute a etapa desejada.

```sh
.venv/bin/python platforms/godot/export.py examples/atol --check
.venv/bin/python platforms/godot/export.py examples/atol --preview
.venv/bin/python platforms/godot/export.py examples/atol --zip build/godot/Atol.zip
.venv/bin/python tests/godot.py ExportTest.test_atol ExportTest.test_corsairs ExportTest.test_expedition ExportTest.test_astar ExportTest.test_visibility_budget -v
```

Para gerar o medidor de um ciclo completo, rode `.venv/bin/python tests/s31_atol.py build/godot/Atol.zip --ciclo`. Veja os [resultados na S31](bench-s31.md) e os [limites do adaptador de clima](../godot/README.md#atmosfera-e-chuva).

Use somente projetos confiáveis. O exportador trabalha em uma cópia temporária, mas a importação pode executar código. Para compactar os modelos, instale a biblioteca de sistema `liblz4` ou rode `.venv/bin/python -m pip install lz4`. O ZIP requer o SDK do CelerOS e o compilador RISC-V. Instale a pasta inteira extraída pelo `celerctl apps install --run caminho/Atol` ou copie para `/sd/apps/`. Mantenha todas as partes dos modelos na mesma pasta.

## Orçamento de geometria

Os 51 setores com ilhas compartilham seis malhas. A grade tem células de 16 × 16 m e o oceano cobre inclusive os canais entre elas. As margens de colisão deixam cerca de 84 × 84 m navegáveis, com mar ao redor. A câmera seleciona os setores por `visibility_range_end` de 22,5 m. O centro do `custom_aabb` acompanha o deslocamento entre a câmera e o centro do campo visível. Até sete setores dividem a cena com 17 objetos permanentes. Os modelos das duas cenas ficam residentes.

| Medida | Triângulos |
| --- | ---: |
| Mundo marítimo, exceto as ondas próximas | 22.413 |
| Teto simultâneo conservador no mar antes das ondas | 4.495 |
| Rasterizados por quadro na navegação e no combate | 10.000 |
| Praia, objetos comuns incluindo o fundo e marcos alternativos | 2.545 |
| Praia, vegetação disponível em oito malhas | 12.610 |
| Rasterizados por quadro a pé no Farol e na Pedreira | 10.000 |

Na praia, a areia e as tábuas do píer têm texturas próprias, assim como o toldo da oficina. O terreno fixo guarda cor e profundidade. Com a câmera parada, a C3D conserva a projeção das copas, samambaias, flores e capim. Para folhas pequenas, guarda a cor e a profundidade de cada amostra. O vento desloca os grupos por pixels inteiros e a C3D repete o teste de profundidade a cada quadro. Se as amostras excederem a reserva, a engine guarda intervalos por linha ou as arestas dos triângulos. A quantidade de capim varia conforme o espaço deixado pelo personagem, ferramentas, recursos e siris. O fundo guardado fica fora da contagem de 10.000.

No mar, as ilhas, os barcos e os projéteis têm prioridade. A água usa o saldo até 10.000 triângulos. Três ondas com direções diferentes deslocam a superfície em até 16 cm na brisa e 29,3 cm no temporal para cada lado do nível médio. A C3D amostra a altura nas coordenadas do mundo e interpola a profundidade de cada triângulo. As cristas podem encobrir o costado, a espuma e a linha de praia. O [shader do Godot](ondas.gdshader) usa os mesmos comprimentos, velocidades e amplitudes em uma malha de subdivisão fixa. A iluminação e a tesselação diferem entre os renderizadores.

### Flutuação dos barcos

A lancha e os três corsários respondem à altura da água no centro, na proa, na popa e nos dois lados. O centro tem peso duplo no cálculo da altura de equilíbrio. A diferença entre os apoios determina a inclinação longitudinal e lateral. O [componente de flutuação](flutuacao.gd) simula a força de restauração e o amortecimento em passos de até 10 ms. A C3D usa as mesmas fases de onda para a malha do oceano e o casco. A resolução da água e as aproximações trigonométricas podem produzir pequenas diferenças na linha de contato.

O Motor II acompanha a transformação da lancha. A câmera da lancha usa campo vertical de 44° e margem de 45 cm nos dois eixos horizontais. Quando o movimento passa de 1,25 m/s em um eixo, a câmera recentraliza esse eixo a 1 m/s. Assim a C3D pode reutilizar a projeção das ilhas durante pequenas oscilações. A colisão, o alcance das armas e o ponto de ancoragem usam a posição do corpo de navegação. A embarcação decorativa junto ao píer na cena a pé permanece fixa.

A C3D projeta as folhas e prepara o terreno antes do primeiro quadro. Esses dados ficam disponíveis nos desembarques sem outra cópia do cenário na memória. Os personagens, os materiais coletáveis e o estado da oficina continuam sendo atualizados durante a partida.

O [teste de combate](../../tests/atol_cases.py) deixa a primeira salva inimiga alcançar a lancha antes de revidar. A verificação compara a partida no Godot com a versão convertida, incluindo a retirada das três embarcações e dos projéteis.

Os testes também reproduzem um abalroamento frontal e o reboque sob fogo contínuo. O percurso de 2.312 quadros compara a coleta dos cinco cristais e a posição e o rumo finais no Godot e na C3D. As trajetórias de perseguição podem divergir. O outro percorre o Farol e a Pedreira em 1.414 quadros. A grade de carga é uma cena independente. Veja as [medições na S31](bench-s31.md) e os [contadores por rodada](../../docs/atol-s31.csv).
