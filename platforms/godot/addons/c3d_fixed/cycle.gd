@tool
class_name C3DCycle
extends Resource
## Canais em ordem de reproducao. Um peso 2 sustenta o canal por dois passos.
@export_range(100,5000,10,"suffix:ms") var step_ms := 800:
	set(value):
		step_ms = value
		emit_changed()
@export var channels: Array[int] = []:
	set(value):
		channels = value
		emit_changed()
@export var weights: Array[int] = []:
	set(value):
		weights = value
		emit_changed()


func describe(limit: int, errors: PackedStringArray) -> Dictionary:
	if channels.is_empty() or channels.size()>64 or step_ms<100 or step_ms>5000:
		errors.append("C3DCycle: use 1 a 64 sinais e passos de 100 a 5000 ms.")
		return {}
	if weights and weights.size()!=channels.size():
		errors.append("C3DCycle: informe um peso por sinal ou deixe todos em branco.")
		return {}
	var ends := []
	var duration := 0
	for i in channels.size():
		var weight := weights[i] if weights else 1
		if channels[i]<0 or channels[i]>=limit or weight<1 or weight>16:
			errors.append("C3DCycle: confira o canal e o peso (1 a 16) do sinal "+str(i+1))
			return {}
		duration += step_ms*weight
		ends.append(duration)
	return {"duration":duration,"ends":ends,"channels":channels.duplicate()}
