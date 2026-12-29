@tool
extends Resource
## Sequencia de sinais para ensaios, memoria e comunicacao por canais numerados de 1 a N.
@export var sequencia: Array[int] = [1,2,3]:
	set(value):
		sequencia = value
		emit_changed()
@export_range(160,1600,10,"suffix:ms") var pulso := 540:
	set(value):
		pulso = value
		emit_changed()
@export_range(110,1200,10,"suffix:ms") var intervalo := 280:
	set(value):
		intervalo = value
		emit_changed()


func describe(channels: int, limit: int, errors: PackedStringArray) -> Dictionary:
	if sequencia.is_empty() or sequencia.size()>limit:
		errors.append(resource_name+": escolha entre 1 e %d pulsos" % limit)
	for n in sequencia:
		if n<1 or n>channels:
			errors.append(resource_name+": canal fora da faixa de 1 a %d" % channels)
	if pulso<160 or pulso>1600 or intervalo<110 or intervalo>1200:
		errors.append(resource_name+": confira a duracao dos pulsos e pausas")
	return {"sequencia":sequencia.duplicate(),"pulso":pulso,"intervalo":intervalo}
