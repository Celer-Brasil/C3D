# Pilot, um recorte jogável do Platformer 3D

O [teste](../tests/godot_platformer.py) baixa arquivos do [Platformer 3D do Godot](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/platformer), sob licença MIT. Confere as identificações Git dos arquivos antes de montar o projeto. O [Ridge](godot-gridmap.md) usava o cubo de outro exemplo. Pilot usa o robô original, a cápsula, a câmera, o esqueleto e os scripts originais de jogador, câmera, moeda e projétil, inclusive o sinal de coleta. O mapa mantém as 2.921 células.

## Como reproduzir

Com [as ferramentas do perfil APP1](godot-native-app.md), libmeshoptimizer e os templates do Godot instalados, execute na raiz do repositório.

```sh
.venv/bin/python tests/godot_platformer.py --all build/pilot
```

O resultado contém o projeto editável em `pilot-godot.zip`, Linux e Windows em modo release, um APK de teste, o aplicativo CelerOS em `pilot.zip`, a licença, seis capturas RGB565 do C++, 61 amostras de física e oito de toque em `reference.json`. Para usar um checkout da revisão fixada, acrescente `--local /caminho/godot-demo-projects`. Sem `--all`, o teste gera o aplicativo e roda a comparação em diretório temporário.

Arraste o joystick esquerdo para cima em direção à moeda próxima. Solte e use a seta dupla para avançar e saltar até a segunda moeda. Use **PULAR** para saltar parado e **ATIRAR** para lançar um projétil. A seta circular restaura a posição. A contagem é preservada quando o personagem reaparece.

### Controles editáveis no Godot

Abra `touch_screen_ui/touch_screen_ui.tscn` no projeto exportado. O gerador inclui o CanvasLayer original, o joystick de Marco Fazio, o HBoxContainer e os dois TouchScreenButton. Os scripts de detecção da tela e do joystick são os do projeto de referência. A C3D personaliza as texturas e as legendas em português. O botão **PULAR** aciona `jump` e **ATIRAR** aciona `shoot` no Input Map.

O joystick controla os dois eixos. A distância do dedo ao centro determina a intensidade. No Inspetor, `clampzone_size` vale 100 e `deadzone_size` vale zero. A zona morta de 0,2 do Input Map ainda se aplica ao movimento. A exportação para Android e S31 acrescenta apenas os atalhos de reposição e de salto com avanço. Este último permite saltar em movimento mesmo com um único contato no APP1.

No PC, o jogo usa o Input Map original e o script oculta a camada em dispositivos sem tela de toque. Veja os [recursos de toque do APP1](godot-ui.md#botões-de-toque-em-canvaslayer).

## O que é nativo na S31

* GDNC fornece a representação intermediária dos seis scripts. A C3D gera C++ para os métodos e a árvore. O módulo APP1 incorpora o modelo e os dados de movimento. O aplicativo ocupa 501.352 dos 524.288 bytes disponíveis e exige um bloco contínuo de 4.008.036 bytes. A árvore com 109 propriedades usa o armazenamento esparso do APP1. Se disponível no computador de exportação, libdeflate comprime o modelo grande no mesmo formato DEFLATE lido pela S31. Em uma medição anterior, o bloco de 500.808 bytes passou de 123.543 para 113.564 bytes comprimidos, com os mesmos quatro quadros RGB565 no replay. Sem a biblioteca, o exportador continua usando zlib. Mudanças de compilador, fontes ou geometria podem esgotar essa margem.
* A [extração das animações](../platforms/godot/dynamics/rig.gd) mantém 18 dos 27 ossos, incluindo os ancestrais necessários. Os seis clipes foram amostrados a aproximadamente 15 Hz. O [avaliador](../platforms/godot/aot/rig.h) interpola poses e aplica os parâmetros de Blend2, filtros de ossos e TimeScale. As amostras ocupam 21.024 bytes depois de expandidas e 8.890 bytes comprimidas.
* Cada árvore suporta uma malha com até 24 ossos e 64 operações. A deformação usa um osso dominante por vértice. Usam-se escalas uniformes positivas e a interpolação de quatérnios é linear normalizada. A animação avança no desenho. Não há paridade geral de sincronização, estados, transições, áudio, root motion ou troca de árvores em execução.
* A cena de teste define `instances = 3` e `recycle = true` no arquivo JSON de exportação. Ao exceder o limite de projéteis, o mais antigo cede a vaga. Por padrão a reciclagem está desligada.
* O teste substitui o Label3D e as cópias visíveis em perspectiva por um contador com Panel, StyleBoxFlat, ColorRect, Label e FontVariation. Os caminhos usados pelo script original permanecem disponíveis. Foram selecionadas duas moedas em posições de teste. Inimigos, demais moedas, sondas de reflexão e decalques ficaram de fora. As moedas conservam a animação de giro. A coleta oculta a malha e dispara a rajada de CPUParticles3D. O projétil simplificado some após 1,5 s e é liberado após 2 s. Os nós de som na S31 têm estado, sem reprodução do áudio deste exemplo.

## Comparação

O [oráculo do Godot](../tests/fixtures/platformer_actor/reference.gd) desliga os streams de áudio durante o ensaio acelerado. O [replay nativo](../tests/fixtures/platformer_actor/replay.cpp) roda no PC com o mesmo C++ e os dados gerados para o módulo. A 120 passos por segundo, as posições são comparadas a cada dez passos durante cinco segundos.

O mesmo toque de avanço entra pela cena do joystick nas duas versões. O teste compara a saída analógica, a posição da alavanca, o canal vermelho da modulação, o vetor de movimento e o índice do contato. A diferença por amostra deve ficar abaixo de 0,0001. No C++ também arrasta sobre o atalho de salto e mantém o contato parado por um quadro. O atalho deve permanecer inativo. A captura de movimento parcial é `analog.raw`.

Depois da comparação física, o teste verifica o tiro pelo TouchScreenButton, recicla projéteis e recarrega a cena com o botão pressionado. Confere se há exatamente dois botões registrados, se o tiro anterior foi cancelado e se **PULAR** tira o jogador do chão sem ativar o avanço. A captura desse teste é `jump-button.raw`. No emulador Android, os botões de pulo e tiro mudaram de textura quando pressionados e o personagem saltou. Um arraste do joystick no emulador coletou a primeira moeda e a alavanca voltou ao centro após a soltura. Na Guition S31, o carregador iniciou 48 nós e registrou heap Duktape do aplicativo igual a zero. Dois intervalos iniciais em repouso deram 12,44 e 13,27 FPS. O avanço coletou a primeira moeda, o disparo elevou a contagem para 52 nós e um salto parado junto à moeda alta levou o contador a dois. A posição vertical passou de −3,998 m a −0,506 m durante o salto. A janela de avanço marcou 11,01 FPS e a interface consumiu 22,81 ms por quadro nessa janela.

| Grandeza | Maior distância entre as amostras |
| --- | ---: |
| Jogador | 2,13 mm |
| Câmera | 2,18 mm |
| Cabeça | 10,7 mm |
| Antebraço esquerdo | 17,2 mm |
| Pé direito | 23,5 mm |
| Projétil nas três primeiras amostras | 1,01 mm |
| Projétil incluindo os ricochetes | 2,17 m |

O estado de contato com o chão, a contagem das moedas e a presença do projétil coincidiram em todas as amostras. A comparação registra o erro após os impactos, sem exigir igualdade entre Jolt e Bullet no ricochete.

Na versão anterior aos novos botões, na Guition S31 com CelerOS 1.22.0, o carregador registrou 35 nós e heap Duktape do aplicativo igual a zero. Quatro janelas de cerca de três segundos em repouso com animação deram 19,45 a 21,66 FPS. Durante o teste de avanço e salto foram registradas janelas de 7,67, 7,08 e 6,25 FPS, com 116,76, 111,82 e 100,03 passos de física por segundo. O limite de 16 passos por quadro impede manter 120 Hz abaixo de 7,5 FPS. O desenho 3D consumiu de 48,6 a 51,9 ms por quadro e o solver consumiu de 3,2 a 3,5 ms. Os demais custos fora da física e do desenho 3D somaram 43,4 a 64,7 ms por quadro, incluindo cerca de 10,4 ms da interface. Os erros em milímetros da tabela foram medidos no PC.

[Patrol e Sentinel](godot-patrol.md) acrescentam os quatro inimigos, o combate e uma segunda variante com o contador Label3D original.
