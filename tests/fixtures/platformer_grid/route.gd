extends Panel

# The start and end of the course lie on opposite sides of the X axis.
# Record the furthest position reached, even if the player falls.
var record := -1

func _process(_delta: float) -> void:
	var player := get_parent() as CharacterBody3D
	var meters := int(clamp(player.position.x - (-9.49833) + 0.5, 0.0, 60.0))
	if meters <= record:
		return
	record = meters
	$Meters.text = str(meters) + " / 60 m"
	$Gauge.value = meters
