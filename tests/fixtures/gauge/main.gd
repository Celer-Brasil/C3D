extends Control

func change() -> void:
	$Boost.ratio = 0.8
	$Boost.size.x = 440
	$Energy.set_fill_mode(TextureProgressBar.FILL_LEFT_TO_RIGHT)
	$Energy.set_as_ratio(0.25)
	$Fuel.value = 99
	$Shield.value = 0
	$Start.value = 4
	$Icon.value = 75
