@tool
extends RefCounted
## Amostragem pura em milissegundos para Godot e rules.py. A borda inicia o proximo sinal.
func cycle_index(track: Dictionary, ms: int) -> int:
	var t := posmod(ms,track.duration)
	for j in range(track.ends.size()):
		if t < track.ends[j]:
			return j
	return 0


func cycle_at(track: Dictionary, ms: int) -> int:
	return track.channels[cycle_index(track,ms)]
