extends Panel

var last_meter := -1

func _process(_delta: float) -> void:
	var player := get_parent() as CharacterBody3D
	var meter := int(clamp(player.position.y + 0.5, 0.0, 14.0))
	if meter == last_meter:
		return
	last_meter = meter
	$Meters.text = str(meter) + " / 14 m"
	$Gauge.value = meter
