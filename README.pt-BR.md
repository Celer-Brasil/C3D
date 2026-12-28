<h1 align="center">
  <a href="docs/brand/"><img src="docs/brand/c3d-logo.svg" alt="C3D · Celer 3D Engine" width="500"></a>
</h1>

[English](README.md) · **Português (Brasil)** · [Guia da engine](docs/guide.pt-BR.md) · [Próximos passos](ROADMAP.md)

A C3D é uma engine 3D escrita em C++17 para sistemas embarcados. Ela desenha pela CPU do **ESP32-S31** com o [CelerOS](https://github.com/Celer-Brasil/CelerOS) e também gera quadros em memória no Linux. A API JavaScript ES5 controla câmeras, luzes, malhas animadas e colisões.

| Salmoura · câmera fixa | Visor 3D · modelo GLB |
| --- | --- |
| ![Dalva atrás do gerador na sala de máquinas](docs/images/s31-salmoura.png) | ![Águia com os contadores de quadros e triângulos](docs/images/s31-aguia.png) |

As duas capturas são da Guition S31. Salmoura desenha os personagens sobre uma imagem pré-renderizada com mapa de profundidade. O Visor 3D usa câmera livre e um importador GLB próprio. [Veja a caravela em tela cheia](docs/images/s31-caravela.png).

No [Venturi](https://github.com/Celer-Brasil/CelerOS-OpenApps/tree/main/projects/Venturi), a rota de voo determina a ordem do cenário. O [renderizador ordenado](ordered.h) aproveita essa ordem para desenhar o vale sem um buffer de profundidade. Compare com a cena [Orbit](examples/orbit), em que você pode girar a câmera livremente e tocar na água para criar ondas nos reflexos.

## Renderize a primeira cena

No Linux, instale um compilador C++17, CMake 3.20+, Python 3.10+ com venv, Node.js 18+ e a biblioteca LZ4 (`liblz4-1` no Ubuntu). Na raiz do repositório, execute os comandos abaixo.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cmake -S . -B build/desktop -DPython3_EXECUTABLE="$(command -v python)" -DCMAKE_BUILD_TYPE=Release
cmake --build build/desktop --parallel
ctest --test-dir build/desktop --output-on-failure
```

Abra **`build/desktop/livre.ppm`** para ver o primeiro quadro. O teste Orbit gera duas malhas articuladas e uma superfície de água no computador e compara o redesenho parcial com o completo durante 400 quadros. Para repetir, execute `build/desktop/c3d_orbit build/desktop/orbit`. O exemplo funciona sem placa e sem os arquivos dos jogos.

<img src="docs/images/orbit.png" width="480" alt="Orbit com quatro faróis âmbar e turquesa renderizados no Linux">

## Recursos disponíveis

- **Rasterização** com buffer de profundidade, recorte no plano próximo, cor RGB565, atualização em blocos de 16 × 8 e uso opcional dos dois núcleos.
- **Visibilidade** com descarte de objetos fora da câmera e [nível de detalhe por objeto](docs/guide.pt-BR.md#visibilidade-e-nível-de-detalhe).
- **[Shaders nativos](docs/guide.pt-BR.md#shaders-nativos)** de vértice e fragmento com parâmetros por objeto, água animada, reflexos planares, ondas por toque e espuma de contato.
- **[Texturas RGB565](docs/guide.pt-BR.md#texturas-rgb565)** com conversão de PNG e JPEG no PC, mipmaps opcionais, correção de perspectiva e limite configurável de triângulos na S31.
- **Iluminação** com luz ambiente, até seis luzes pontuais, direcionais ou holofotes por cena, névoa e sombras no chão.
- **Animação** com ossos rígidos, clipes glTF `LINEAR` e `CUBICSPLINE`, transições, reprodução de ida e volta e objetos presos aos ossos.
- **Toque** com órbita por arraste e zoom por pinça no [controle ES5 opcional](orbit.js).
- **Ferramentas** para importar um subconjunto de glTF 2.0, gerar malhas, preparar ambientes no Blender e compactar cor e profundidade com LZ4.

O Orbit 0.9.0 sustentou **46,30 FPS** na Guition S31 com mipmaps e resolução adaptativa. A vista padrão usa 256 × 150 internamente e ocupa o painel de 1024 × 600. A engine e os modelos compartilham 512 KiB de PSRAM. [Medições e limites](docs/guide.pt-BR.md#medição).

## Compilar para o CelerOS

Com o compilador RISC-V do ESP-IDF instalado e uma cópia do CelerOS, execute
`bash platforms/celeros/build.sh /caminho/do/CelerOS`. O script gera e verifica **`build/Orbit/`**. A placa precisa do [perfil experimental CLRN](https://github.com/Celer-Brasil/CelerOS/blob/main/boards/guition-s31/README.md#experimental-clrn-loader-from-microsd-or-littlefs). Use apenas código, pacotes e cartões confiáveis em bancada. O código nativo roda com privilégios. O firmware padrão desativa o carregador.

Veja o [app Orbit](examples/orbit/main.js), a [entrada C++](engine.cpp), a [API JavaScript](c3d.js) e o [guia de contribuição](CONTRIBUTING.md).

## Licença

A C3D nasceu no CelerOS. A engine e os cabeçalhos da ABI do CelerOS incluídos aqui são distribuídos sob a [GNU GPL v3](LICENSE).
