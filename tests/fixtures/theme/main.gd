extends Control


func _on_route_toggled(active: bool) -> void:
	if active:
		$Route.text = "Ocultar rota"
		$Info.text = "Rumo a nordeste\n12 milhas até o farol"
	else:
		$Route.text = "Mostrar rota"
		$Info.text = "Vento a favor\nMar calmo na enseada"
	$Sail.disabled = not active


func _on_sail_pressed() -> void:
	$Title.text = "Em viagem"
	$Info.text = "Rumo a nordeste\n9 milhas até o farol"
	$Route.visible = false
	$Sail.visible = false
	$Distance.ratio = 0.25
	$Distance.visible = true
