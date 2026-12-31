extends Node

# Usado só pelo oráculo (oracle.gd). É o último filho do root, então o _process
# roda depois do _process da cena, que já moveu a câmera. Grava por quadro:
# forced = get_screen_center_position() com a posição já movida (é o que o
# runtime desenha no mesmo quadro); shown = o que o viewport tinha ao fim do
# _process, isto é, o que o Godot desenha neste quadro (um quadro atrasado).
var cam: Camera2D
var steps := 10
var first := Vector2.ZERO
var frames := 0
var trace := []


func _process(_delta: float) -> void:
	if frames == 0:
		trace.append([first.x, first.y])
	frames += 1
	# Mudanças de limite antes da leitura, como o driver faz antes de step().
	if frames == 5:
		cam.limit_left = 300
	if frames == 8:
		cam.limit_right = 500
		cam.limit_top = 100
	var shown: Vector2 = cam.get_screen_center_position()
	cam.force_update_scroll()
	var forced: Vector2 = cam.get_screen_center_position()
	trace.append([forced.x, forced.y, cam.position.x, cam.position.y, shown.x, shown.y])
	if frames == steps:
		print("TRACE ", JSON.stringify({"trace": trace, "limits": [cam.limit_left, cam.limit_top, cam.limit_right, cam.limit_bottom]}))
		get_tree().quit()
