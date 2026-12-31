# Maré Alta

Zarpe da enseada e navegue **doze milhas até a Ilha do Farol**. O menu que era
exemplo de tema da C3D (`tests/fixtures/theme`) virou um jogo curto de
navegação, feito para a tela de 1024 × 600 da Guition S31.

![Menu da Maré Alta na S31](../../docs/images/mare-alta-menu.png)

![Navegando entre as rochas na S31](../../docs/images/mare-alta-jogo.png)

## Como jogar

- **Godot:** A e D ou as setas viram o leme, P ou II pausa.
- **S31 e Android:** segure os lemes nos cantos inferiores. Dois dedos no centro saem.

Desvie das rochas. O casco aguenta três batidas. Leia o painel **Vento**: a
rajada a favor acelera o barco e as rajadas de través empurram para um lado.
A viagem dura cerca de um minuto. A melhor travessia fica guardada no aparelho.

## Exportar

```sh
# Perfil ES5, o aceito pela Loja do CelerOS: escreve em ../CelerOS-OpenApps/apps/Maré Alta
.venv/bin/python examples/store.py mare-alta

# Perfil APP1, em C++ nativo, para instalar pelo microSD
GDNC=/caminho/gdnc .venv/bin/python platforms/godot/export.py examples/mare-alta --zip build/mare-alta.zip
```

O projeto passa nos dois perfis: `c3d.export.json` guarda `"runtime": "app1"` e o
empacotador remove a opção para gerar o pacote da Loja. Os lemes são
`TextureButton` com `button_down` e `button_up`, por isso funcionam no Godot, no
Android e nos dois perfis da S31.

## Truques de desempenho

Medido na Guition S31 (CelerOS 1.22.0, API 70) com `celerctl top`, durante a navegação:

| Versão | ES5 (Loja) | APP1 (microSD) |
| --- | ---: | ---: |
| Primeira: mar rolando com três faixas de 1024 px | 6–7 FPS | 6 FPS |
| Sem as faixas e sem o `ColorRect` de tela cheia | 12–13 FPS | 13–16 FPS |
| Final: esteira presa ao barco e painel esparso | 10–14 FPS | 19–35 FPS |
| Final, com a troca de buffers sem cópia do runtime 2D | 10–14 FPS | 22–46 FPS |

O gargalo é a escrita na PSRAM, não o script. Até o runtime 2D do APP1 passar a
trocar buffers com o firmware (`acquireFb`), cada quadro ainda copiava o
framebuffer de trabalho para o painel: 17 a 38 ms só de apresentação em tela
cheia, que é o que dava os 6 FPS da primeira linha. Com a troca, o present cai
para 0,2 a 0,4 ms e sobra só o desenho. No APP1 o retângulo sujo é a união de
tudo que mexeu; por isso as ondas ficam na coluna do barco em vez de espalhadas,
e o relógio e as milhas só mudam quando o valor exibido muda. No ES5, qualquer
sprite em movimento força o redesenho integral, então o fundo vem da
`default_clear_color` e nada grande se move. As barras são dois `ColorRect`,
porque o `ProgressBar` do ES5 não desenha o preenchimento. Nada de física: a
colisão do barco é uma comparação de distâncias por eixo.

## Licença

GPL v3, como a C3D. Veja [LICENSE.md](LICENSE.md).
