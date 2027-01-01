@tool
class_name C3DFocusGraph
extends RefCounted
## Centros dos controles, em pixels. Desempate pela ordem da cena.
const DIRECTIONS := [Vector2.LEFT,Vector2.RIGHT,Vector2.UP,Vector2.DOWN]


static func neighbor(areas: Dictionary, origem: String, direcao: Vector2) -> String:
	var melhor := INF
	var destino := origem
	for id in areas:
		var delta: Vector2 = areas[id].get_center() - areas[origem].get_center()
		var frente := delta.dot(direcao)
		var lateral := absf(delta.cross(direcao))
		if frente > 0 and lateral <= frente and frente + lateral * 3 < melhor:
			destino = id
			melhor = frente + lateral * 3
	return destino


static func build(areas: Dictionary, errors: PackedStringArray) -> Dictionary:
	var links := {}
	for id in areas:
		links[id] = []
		for direction in DIRECTIONS:
			links[id].append(neighbor(areas,id,direction))
	for start in areas:
		var queue := [start]
		var reached := {}
		while queue:
			var id: String = queue.pop_back()
			if id in reached:
				continue
			reached[id] = true
			queue.append_array(links[id])
		if reached.size()!=areas.size():
			errors.append("Direcional: ha controles inacessiveis a partir de "+str(start))
			break
	return links
