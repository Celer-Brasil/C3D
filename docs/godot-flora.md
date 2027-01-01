# Flora procedural na S31

O C3D usa o gerador do [godot-flora](../../godot-addons/godot-flora) em duas etapas. Na exportação, o Godot resolve as opções do Inspector e a variante da espécie. Ao abrir a cena, a S31 gera tronco, galhos e copa em RAM. Uma mudança de semente altera o resultado sem criar outra cena de modelo.

Na Guition S31, uma cena de Flora usa APP1 automaticamente. O pacote de demonstração Bosque contém `app.json` e `main.clrn`. As receitas ficam embutidas no módulo e a árvore é construída na RAM durante a inicialização. Para reproduzir, execute `.venv/bin/python tests/godot_addon_pack.py --scene Bosque` na raiz da C3D.

## Preparar o projeto

Na cópia de trabalho de `godot-addons/godot-flora`, compile a extensão de desktop com `tools/build.sh` e instale com `tools/install.sh /caminho/do/projeto`. O instalador copia o cabeçalho portátil junto com o addon. A extensão, o script e o cabeçalho precisam ser da mesma versão.

Adicione um `FloraTree3D`, defina o preset e ajuste a semente, os campos, a idade e as cores. Também são aceitas espécies em RON ou YAML. Use a [exportação normal do C3D](godot-projects.md). Não existe uma etapa intermediária de criação de modelos de vegetação.

Para `FloraForest3D`, aponte o metadado `c3d_map` para o JSON de espécies e posições, por padrão `res://data/flora.json`. O formato é o de `load_map` do addon. A S31 carrega um recorte fixo. A posição do nó no Godot corresponde ao centro escolhido no mapa original.

| Metadado do nó | Padrão | Uso |
| --- | --- | --- |
| `c3d_center` | `Vector3.ZERO` | Centro original, inclusive a altura de referência |
| `c3d_radius` | 48 m | Raio horizontal de seleção, de 1 a 96 m |
| `c3d_limit` | 12 | Posições mais próximas, até 24, respeitando os slots livres da cena |

O exportador informa quantas posições entraram. Não faz streaming ao caminhar. A partir do primeiro limite de LOD ou de 14 m, o que ocorrer antes, a árvore usa a representação distante. No VaelGo, o recorte em `Vector3(15, 38.71, 13)` começa no carvalho `city_oak_ne`. O terreno e as correções que o jogo aplica em tempo de execução ficam a cargo da cena.

## O que é compartilhado

O hook opcional `_c3d_export()` roda no nó fora da árvore de execução, sem chamar `_ready()`. A consulta `params` resolve o mesmo catálogo, semente, campos e opções categóricas usados pelo Godot. O arquivo `branching.h` do addon contém o gerador aleatório, a distribuição dos ramos primários e a curva de copa. Tanto a extensão de desktop quanto o módulo da placa compilam esse código.

O [empacotador](../platforms/godot/flora.py) grava uma receita `flora.v1` de 140 bytes por combinação distinta de parâmetros, base e detalhe, além do cabeçalho e osso raiz do C3M. A posição do objeto fica separada. O ZIP não leva os modelos de referência `.flora`, a GDExtension nem o código-fonte. Esses modelos continuam disponíveis para PC e Android.

O [construtor na placa](../core/flora.inc) escolhe o ramo mais longo por faixa de altura, usa copas de poucas faces e divide os lotes entre os núcleos. A aproximação trigonométrica e essa seleção reduzem o detalhe. A idade inicial controla a escala. Crescimento contínuo, frutos, corte, fogo, colheita e rebrota do simulador de floresta ficam fora deste perfil.

| Detalhe | Vértices reservados | Triângulos reservados | RAM por receita |
| --- | ---: | ---: | ---: |
| Próximo | 128 | 192 | 3.456 bytes |
| Distante | 64 | 96 | 1.728 bytes |

A reserva é conservadora e entra no cálculo de RAM e dos lotes antes da compilação. Árvores iguais com translações diferentes compartilham a geometria. A geração acontece ao carregar o pacote, sem alocação por quadro.

## Verificação

Na raiz da C3D, rode `.venv/bin/python tests/godot_flora.py`. O teste importa só o catálogo de parâmetros, exerce os 22 presets nos dois detalhes e outra semente, verifica a ausência de geometria gravada, os limites dos dois lotes e o recarregamento. Consulte também os [outros addons](godot-addons.md).
