# Truck Town no C3D

A demonstração [Truck Town](https://github.com/godotengine/godot-demo-projects/tree/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/truck_town) exercita veículos, seleção de opções e uma cidade com colisões estáticas. O [teste](../tests/godot_truck_town.py) verifica cada arquivo contra a revisão indicada no [manifesto](../tests/fixtures/truck_town/files.json). O projeto de origem permanece intacto. O teste cria duas cenas parciais em diretórios temporários.

## Reprodução

Configure o Godot, o GDNC e o SDK do CelerOS conforme o [guia APP1](godot-native-app.md). Na raiz do C3D, rode o comando abaixo. Para usar uma cópia local, acrescente `--local /caminho/para/godot-demo-projects`.

```sh
.venv/bin/python tests/godot_truck_town.py --all
```

O diretório `build/truck-town` recebe o projeto Godot da pista, o aplicativo CelerOS com `assets.bin`, os executáveis de PC, o APK de depuração, capturas nativas e `reference.json`. Sem `--all`, o teste dispensa os modelos de exportação dos outros sistemas. O perfil APP1 usa física a 120 Hz, geometria compacta, 896 KiB para o Bullet e escala de renderização 4.

- **Truck Drive** conserva a malha, a colisão, as quatro rodas, os parâmetros de suspensão e os trechos de direção, aceleração, ré e câmera externa da minivan. A pista delimitada substitui a cidade. A aceleração é automática na tela de toque. Use os controles da esquerda para esterçar e o inferior direito para frear e dar ré. No PC, use as ações originais do projeto.
- **Menu** usa os painéis de horário e de opções da cena de seleção. O teste alterna opções, repete a seleção, verifica a caixa independente e muda a seleção por script. Compara a ordem dos sinais e os valores de `button_pressed` com o Godot. Essa cena é testada separadamente da pista.

O C++ nativo aplica `engine_force`, `steering` e `brake` às rodas e atualiza suspensão, orientação e rotação. O teste no PC executa o mesmo código do APP1 com sanitizadores e compara 12 amostras em seis segundos com Godot/Jolt. O JSON registra quadro, posição XYZ, velocidade XYZ, direção, força, número de rodas em contato e RPM da primeira roda. O campo `errors` contém as diferenças de posição, módulo da velocidade, direção, força e RPM. O Bullet pode divergir do Jolt na curva. As tolerâncias estão em `compare()` e se aplicam só a essa trajetória.

## Ensaio na S31

Com `C3D_PROFILE=1`, o log informa o chassi, a quantidade de rodas em contato, RPM da primeira roda, direção em milirradianos e força do motor. O valor de RPM mantém o sinal. A força pode voltar a ser positiva antes de o veículo parar de andar para trás.

Em uma Guition S31 com CelerOS 1.22.0, o aplicativo de 60 nós iniciou pelo SD com `app heap Duktape=0`. Quatro intervalos de três segundos registraram de 19,57 a 20,60 FPS. Ao acionar a ré, a leitura chegou a −414 RPM. Após a retomada, uma amostra de curva registrou 543 RPM, 312 mrad e quatro rodas com contato. Esses valores são da pista de teste com telemetria ativa.

## Projeto completo

```sh
.venv/bin/python tests/godot_truck_town.py --original
```

Essa opção tenta exportar o projeto completo sem recortar cenas ou scripts. Enquanto houver recursos incompatíveis, o comando retorna erro. Entre os bloqueios atuais estão o texto girado e as animações de cor do turbo, o gradiente do velocímetro, os sons OGG, os materiais de céu, as partículas de escapamento, a transparência das folhas, Decal e AudioListener3D. A composição nativa atual requer um único nível 3D fixo, enquanto o jogo instancia cada veículo a partir de uma cena separada. Os caminhões articulados ainda dependem de suporte a juntas no APP1. O sucesso da pista e do painel cobre apenas os recursos que eles exercitam.
