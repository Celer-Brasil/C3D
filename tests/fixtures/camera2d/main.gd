extends Node2D

# Alvos da câmera por quadro: o quadro 1 mantém a posição da cena, os índices 0
# e 1 não são usados. Cobre o centro da região, cada borda, cantos, fora da
# região e valores fracionários. O oráculo (observer.gd) lê a câmera depois
# deste _process.
var targets := [Vector2(0, 0), Vector2(0, 0), Vector2(400, 250), Vector2(0, 0), Vector2(600, 400), Vector2(260, 140), Vector2(540, 320), Vector2(-500, 900), Vector2(700, 450), Vector2(123.5, 77.25), Vector2(260, 140)]
var frame := 0


func _process(_delta: float) -> void:
	frame += 1
	if frame > 1 and frame < targets.size():
		$Cam.position = targets[frame]
