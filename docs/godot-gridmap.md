# Ridge e o GridMap do Platformer 3D

O teste importa as 2.921 células de [stage.tscn do Platformer 3D](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/platformer), incluindo as substituições da instância de GridMap. A cena de teste usa Cubio como personagem, a câmera do Platformer, parâmetros de salto adaptados e um painel de avanço em metros. O recorde continua visível após reiniciar a posição. A cena completa do Platformer ainda depende de animação esquelética, inimigos, moedas, partículas e outros recursos ausentes neste teste.

## Reprodução

Com as dependências de [APP1](godot-native-app.md) e os templates de exportação instalados, execute na raiz do repositório.

```sh
python3 tests/godot_gridmap.py --all build/ridge/deliver
```

Sem `--all`, o teste compila apenas para CelerOS e para o replay local. Para usar um checkout da revisão fixada em vez de obter os arquivos pelo GitHub, acrescente `--local /caminho/godot-demo-projects`. O teste verifica as revisões de cada arquivo antes de construir a cena. O arquivo `ridge-godot.zip` contém o projeto editável e as opções de exportação. Abra `project.godot` no Godot 4.8.

## Verificações

- Os 2.921 raios verticais incluem origens dentro de blocos. Na referência, 2.832 raios acertam o mapa. O teste exige o mesmo resultado de presença e valida a altura com tolerância de 2 mm.
- O primeiro percurso mede 17 posições, estado do chão, saltos, pouso e reinício. O segundo mantém avanço e salto pressionados contra a parede. As posições da segunda rota só são comparadas de perto até o passo 600. Depois, a câmera contorna a quina por caminhos diferentes e o teste verifica a plataforma de pouso.
- O replay C++ usa ASan e UBSan no computador. As comparações numéricas usam o Godot com Jolt e o módulo nativo com Bullet. Os testes físicos na S31 verificam separadamente a abertura, o movimento, o painel e o retorno ao launcher.

## Limites do perfil nativo

A C3D agrupa caixas alinhadas e contíguas. Para raios diretos e RayCast3D, guarda as subdivisões regulares de cada eixo e calcula a face interna mais próxima. Caixas de comprimentos incompatíveis permanecem separadas. O índice de forma identifica a caixa agrupada. Cenas com ShapeCast3D conservam as formas individuais e podem esgotar a arena do Bullet em níveis grandes. O GridMap é estático, sem edição de células durante a partida.

A geometria do nível soma 14.752 triângulos após simplificação. A C3D escolhe setores pela distância à câmera. Há 121 setores e um alcance mínimo de 10 m nesta cena, com teto conservador de 4.912 triângulos simultâneos. A geometria distante pode aparecer ao aproximar a câmera. A colisão continua ativa em todo o mapa. Há suporte para um mapa grande por exportação e até 31 outras malhas permanentes. O limite de 32 formas por corpo continua valendo para os demais corpos.

## Medições na Guition S31

CelerOS 1.22.0, API 70, APP1 sem heap Duktape. Em cada versão o teste fez quatro toques de 3.350 ms em avanço combinado com salto, na posição física (850, 444). Os números são médias simples das janelas distintas de cerca de 3 s em que o aplicativo redesenhou pelo menos 95% dos quadros. O contador usado foi `redraw_x100`, pois a frequência do laço também inclui quadros sem mudança. O painel e os botões ficaram em 1024 × 600.

| Mundo 3D | Física solicitada | Física medida | Janelas | Redesenhos/s | Desenho 3D | UI | Bloco contíguo |
|---|---:|---:|---:|---:|---:|---:|---:|
| 512 × 300 | 120 Hz | 116,71 Hz | 3 | 7,57 | 51,79 ms | 9,35 ms | 3.962.996 B |
| 256 × 150 | 120 Hz | 119,01 Hz | 4 | 9,10 | 31,91 ms | 9,25 ms | 4.112.692 B |
| 256 × 150 | 60 Hz | 59,93 Hz | 3 | 11,46 | 32,80 ms | 9,35 ms | 4.112.660 B |

Os valores representam uma execução por configuração. O movimento e o enquadramento variam, em especial quando muda a frequência da física. Em 256 × 150, o rasterizador mantém duas imagens para comparar as regiões alteradas. Por isso o bloco de memória cresce mesmo com menos pixels no mundo. No perfil de referência o primeiro quadro levou 410,303 ms. Se o sistema não tiver um bloco livre suficiente, a abertura pode falhar mesmo com PSRAM total disponível.

Para reproduzir as duas variantes, extraia o projeto editável, mude `scale` para 4 em `c3d.export.json` e execute `python3 platforms/godot/export.py CAMINHO --native-app --zip ridge-120hz-256.zip`. Para a última linha, mude também `physics/common/physics_ticks_per_second` para 60 nas configurações do projeto e exporte com outro nome. A comparação automática de posições usa a configuração original de 120 Hz.

Na primeira tentativa com 2.988 formas separadas, a placa reiniciou durante a abertura. A causa exata não foi registrada. As três versões da tabela usam 1.058 formas e o alocador do SDK que pesquisa apenas blocos livres. O teste não quantifica o ganho isolado de remover Duktape.
