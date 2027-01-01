# Quaternius e personagens articulados da C3D

## No editor do Godot

Ative **C3D** ou **C3D · Câmeras fixas** em **Projeto → Configurações do
projeto → Plugins** no Godot 4.8. Abra **Projeto → Ferramentas → C3D -
Esqueleto e animações**. A janela usa cópias das cenas salvas e não altera a
cena aberta. Use arquivos de origem confiáveis.

![Corrida da UAL2 com o joelho selecionado nos dois esqueletos](images/rig-editor.png)

1. **Abrir origem** aceita um ZIP Source da UAL2, um GLB ou uma cena Godot.
   Use **Novo ator simplificado** para reduzir uma malha com esqueleto.
   Para converter somente as animações, use **Abrir ator** e escolha um
   arquivo `.tscn` da C3D no projeto.
2. No **Mapa de ossos**, a coluna **Destino** identifica cada osso da C3D.
   Edite o nome com um duplo clique ao criar um ator. Use **+ Osso** e
   **Remover** para ajustar a seleção. Em **Origem**, escolha a articulação
   correspondente. Cada osso de origem pode aparecer apenas uma vez.
   Para um ator existente, marque **↓** em segmentos que apontam para baixo
   no repouso do destino quando a fonte está em pose T.
3. Confira a **Frente** do original e clique em **Atualizar prévia** após
   alterar o mapa ou a redução. A contagem abaixo dos modelos informa
   quantos ossos, vértices e triângulos ficaram. **Automático** restaura
   as sugestões. **Carregar** e **Salvar** na tabela usam o perfil JSON.
4. Filtre por `Sprint_Shield_Loop`. Use **Reproduzir**, a barra de tempo,
   **−1** e **+1** para inspecionar as poses. Arraste numa vista para girar
   ambas e use a roda para aproximar. Marque **Ossos** e selecione uma linha
   da tabela para destacar a mesma articulação nos dois modelos. A velocidade
   de reprodução afeta só a prévia. **FPS** e **Ciclo** alteram o clipe salvo.
5. **Converter clipe** grava o recurso `.tres` exibido. **Salvar ator** gera
   uma cena nova com a malha, a pele, o perfil embutido e o clipe selecionado,
   quando há animações. No plugin geral, marque o clipe escolhido como
   **Autoplay** no AnimationPlayer para incluí-lo na exportação animada.
   Escolha nomes novos para experimentar sem substituir seus recursos.

Projetos de câmeras fixas podem listar caminhos de atores em
`c3d_fixed/actors`. Para preencher o mapa automaticamente ao escolher uma
cena, defina `c3d_fixed/rig_profiles` com um dicionário em que cada chave
é o caminho da cena e o valor é o caminho do JSON. O Salmoura usa esse
recurso para a Dalva.

## Linha de comando

As duas ferramentas também rodam no computador com Godot 4.8. Use um projeto
com a pasta [addons/c3d_fixed](../platforms/godot/addons/c3d_fixed) e execute os
comandos no diretório de `project.godot`. O ZIP original da UAL2 pertence ao
ambiente de criação. A placa recebe a malha rígida e os clipes compactados.

## Criar um ator com menos ossos

[**simplify_rig.gd**](../platforms/godot/addons/c3d_fixed/simplify_rig.gd)
aceita o ZIP Source da Universal Animation Library 2, o GLB já extraído ou
uma cena `.tscn`. O ZIP usa o arquivo `Unreal-Godot/UAL2.glb`.

```sh
pacote="$HOME/Downloads/Universal Animation Library 2[Source].zip"
godot --headless -s addons/c3d_fixed/simplify_rig.gd -- "$pacote" res://ator.tscn --fit
```

O perfil padrão mantém 16 ossos do humanoide Quaternius. O programa reconecta
cada articulação ao ancestral mantido mais próximo e preserva a posição das
articulações em repouso. Para cada vértice, soma os pesos que passaram ao
mesmo osso e escolhe a maior soma. A saída tem uma superfície, um
`Esqueleto/Modelo`, uma pele com uma influência por vértice e um
`AnimationPlayer` com biblioteca vazia. O mapa fica nos metadados de
`Esqueleto` para a próxima etapa.

* A cena deve ter um único Skeleton3D com transformação global identidade.
  Use metros e malhas trianguladas com normais e Skin vinculada ao esqueleto.
  Aplique as transformações antes de exportar, inclusive escalas negativas.
* A C3D aceita até 24 ossos, 2.048 vértices e 4.000 triângulos neste fluxo.
  Sem `--fit`, exceder o limite interrompe a conversão. Com `--fit`, o programa
  testa células de 5 a 80 mm, agrupando vértices da mesma cor e do mesmo osso.
  No manequim da UAL2, 65 ossos e 8.546 vértices viraram 16 ossos, 1.982 vértices
  e 3.410 triângulos com células de 30 mm.
* O resultado usa cores de vértice e a cor base dos materiais. Texturas, UVs,
  morph targets e animações originais ficam de fora. Inspecione articulações,
  detalhes e silhueta. O agrupamento pode arredondar arestas e remover
  elementos pequenos. Um modelo já simplificado dispensa esta etapa.

## Converter clipes

[**convert_animation.gd**](../platforms/godot/addons/c3d_fixed/convert_animation.gd)
lista as animações e gera um recurso `.tres` por chamada. Use uma fonte com
um único AnimationPlayer e um único Skeleton3D.

```sh
converter=addons/c3d_fixed/convert_animation.gd
godot --headless -s "$converter" -- "$pacote" --list
godot --headless -s "$converter" -- "$pacote" res://ator.tscn Sprint_Shield_Loop res://corrida.tres - 15 loop
godot --headless -s "$converter" -- "$pacote" res://ator.tscn Shield_Dash res://esquiva.tres - 30 once
```

Após o destino, os três argumentos opcionais são perfil JSON (`-` usa o
perfil embutido ou os mesmos nomes), amostras por segundo (1 a 60, padrão 15)
e repetição (`loop` ou `once`). Sem o último argumento, nomes terminados em
`_Loop` se repetem. A duração é arredondada ao intervalo de amostragem mais
próximo. O último quadro é incluído apenas em ações únicas. O limite é 3.601
poses por clipe. Use clipes no lugar quando o controle desloca o personagem.

Abra a cena resultante. Em **AnimationPlayer → Gerenciar animações**, carregue
os recursos na biblioteca padrão e dê a cada clipe o nome esperado pelo jogo.
Confira os apoios e a direção da arma. O conversor genérico transfere a pose
e a translação da raiz. Marcadores, correções específicas do personagem e
sincronia com as ações do jogo ficam no projeto. Para aplicar ajustes antes
da gravação, use `prepare`, `sample`, `new_clip` e `key` de
[retarget.gd](../platforms/godot/addons/c3d_fixed/retarget.gd).

## Perfil personalizado

Para selecionar ou renomear ossos, forneça o caminho do JSON após o destino
do simplificador e antes de `--fit`. No conversor, use o caminho no lugar de
`-`. Exemplo mínimo de hierarquia com quatro ossos para ensaio do tronco

```json
{
  "forward": "+Z",
  "bones": {
    "quadril": "pelvis",
    "ventre": "spine_01",
    "peito": "spine_03",
    "cabeca": "Head"
  }
}
```

As chaves são nomes no destino e os valores são nomes na origem. Mantenha
uma única raiz comum e mapeie cada osso do destino uma vez. Em um ator já
existente, use `Esqueleto` como filho direto, pais antes dos filhos e bases
identidade em repouso. `forward` indica a frente da origem, `+Z` para UAL2
ou `+X` para um modelo já orientado como os atores da C3D no Godot.
O campo opcional `down` lista nomes de destino cujos segmentos apontam para
baixo em repouso quando a fonte usa uma pose T. O simplificador mantém a
pose de repouso da fonte e remove esse ajuste do perfil embutido.

## Conferir o fluxo completo

Na raiz da C3D com as dependências de Python instaladas, rode
`python3 tests/rig_tools.py "$pacote"`. O teste cria um projeto temporário,
simplifica o manequim, carrega corrida e esquiva, mede a movimentação do pé
e passa por `author.gd`, `fixed.articulated` e `modelkit.write_pack`.
Também verifica rejeição por orçamento, perfil duplicado, frequência inválida
e nome de clipe ausente. O arquivo da Quaternius não é incluído no repositório.


Para testar os dois menus no editor sem abrir seu projeto, execute
`python3 tests/rig_editor.py "$pacote"`. O teste cria projetos descartáveis,
confere as prévias, altera o mapa, verifica as rejeições, reabre uma cena e
compara o clipe salvo com a conversão pela linha de comando.
