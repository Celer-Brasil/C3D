extends Control

func switch_view() -> void:
	$Scale/Picture.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	$Tile/Picture.flip_h = true
	$Keep/Picture.set_flip_v(true)
	$Center/Picture.set_stretch_mode(TextureRect.STRETCH_TILE)
	$Fit/Picture.size = Vector2(160, 192)
	$FitCenter/Picture.flip_h = true
	$FitCenter/Picture.flip_v = true
	$Cover/Picture.size = Vector2(212, 104)
	$Clip/Picture.flip_h = false
	$Clip/Picture.stretch_mode = TextureRect.STRETCH_SCALE
