extends Control

var cool := false

func change_lights() -> void:
	cool = not cool
	if cool:
		$Lights.modulate.a = 1.0
		$Lights/Berry.self_modulate = Color(0.14, 0.8, 1.0, 0.7)
		$Lights/Gold.self_modulate = Color(0.54, 0.26, 1.0, 0.86)
		$Pins.self_modulate.a = 0.77
	else:
		$Lights.modulate.a = 0.8
		$Lights/Berry.self_modulate = Color(0.85, 0.12, 0.44, 0.9)
		$Lights/Gold.self_modulate = Color(1, 0.58, 0.11, 0.72)
		$Pins.self_modulate = Color.WHITE
