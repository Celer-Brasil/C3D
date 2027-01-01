# Campo Minado Godot

Jogo original: **Minesweeper** de Awfy (Awf Ibrahim, [@Awfyboy](https://github.com/Awfyboy)),
revisão [`8ec5dff`](https://github.com/Awfyboy/Minesweeper/tree/8ec5dff0abe22b09c7af14cc0c737143e3493233),
sob licença MIT. As regras, a primeira jogada segura, a abertura em cadeia e a ideia de
tratar cada casa como um `TextureButton` que guarda o próprio estado vêm daí.

Este port mantém a mesma licença. Em relação ao original, mudou o layout para a tela de
1024 × 600 da Guition S31, a arte (SVGs gerados por `tools/make_sprites.py` em 40, 30 e
26 px), a interface em português (painel lateral, botão Bandeira, grade personalizada com
passos em vez de sliders), o pool fixo de casas no lugar de instanciar a cada partida e a
abertura em cadeia com pilha explícita em vez de recursão.

---

MIT License

Copyright (c) 2025 Awfy

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
