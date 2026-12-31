extends Node2D

# Roteiro por quadro para a medição e a paridade do desenho parcial (dt fixo).
# A atribuição completa de position passa pelo setter vigiado; a escrita por
# eixo (position.x += ...) não passa, e o tradutor avisa o runtime depois dela.
# 1-10 repouso · 11-40 o Hero anda (um sprite, setter) · 41-50 repouso ·
# 51-60 o Hero anda (setter) e o Foe sobe por eixo (dois sprites distantes) ·
# 61-70 repouso, o Label muda no 66 · 71-80 o TileMapLayer anda por eixo (só na
# cena tiles) · 81-100 o Hero sai pela borda direita (setter) · 101-110 repouso ·
# 111-120 o Hero entra cortado pela borda esquerda, por eixo · 121-130 repouso.
var frame := 0
var hx := 30.0


func _process(_delta: float) -> void:
	frame += 1
	if frame == 111:
		hx = -30.0
		$Hero.position = Vector2(hx, 60.0)
	if walking(11, 40) or walking(51, 60) or walking(81, 100):
		hx += 6.0
		$Hero.position = Vector2(hx, 60.0)
	if walking(51, 60):
		$Foe.position.y -= 8.0
	if frame == 60:
		$Foe.position.x = 302.0
	if frame == 66:
		$Score.text = "SCORE 7"
	var tiles := get_node_or_null("Tiles")
	if tiles != null and walking(71, 80):
		tiles.position.x += 3.0
	if walking(111, 120):
		$Hero.position.x += 6.0


func walking(a: int, b: int) -> bool:
	return frame > a and frame <= b
