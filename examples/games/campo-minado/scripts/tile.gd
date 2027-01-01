extends TextureButton
class_name Tile

## Uma casa do campo. A lógica do jogo fica em main.gd; a casa guarda o próprio
## estado e avisa o jogo quando recebe um toque. Toque longo (450 ms) chega como
## botão direito nos dois perfis da S31.

# posição no vetor do jogo
var virtual_pos: int = 0

# linha e coluna da casa na grade
var row: int = 0
var column: int = 0

# estado da casa: 0 = livre, 1 = número, 2 = mina (constantes de main.gd)
var state: int = 0

# quantas minas há nas casas vizinhas
var mines_nearby: int = 0

# a casa ainda não foi aberta
var is_hidden: bool = true

# o jogador marcou a casa com uma bandeira
var is_flagged: bool = false

# nó main.gd, definido quando o pool é criado
var game: Node = null


# Toque abre a casa; toque longo (botão direito) alterna a bandeira.
func _on_gui_input(event: InputEvent) -> void:
	if not is_hidden:
		return
	if event is InputEventMouseButton and event.pressed:
		if event.button_index == MOUSE_BUTTON_LEFT:
			game.on_tile_pressed(virtual_pos, MOUSE_BUTTON_LEFT)
		elif event.button_index == MOUSE_BUTTON_RIGHT:
			game.on_tile_pressed(virtual_pos, MOUSE_BUTTON_RIGHT)
