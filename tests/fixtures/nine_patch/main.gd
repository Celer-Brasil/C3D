extends Control

func change() -> void:
	$A.draw_center = false
	$B.set_h_axis_stretch_mode(NinePatchRect.AXIS_STRETCH_MODE_TILE_FIT)
	$B.size.x = 253
	$C.set_patch_margin(SIDE_LEFT, 24)
	$C.patch_margin_right = 40
	$D.axis_stretch_vertical = NinePatchRect.AXIS_STRETCH_MODE_TILE_FIT
	$E.set_draw_center(not $E.is_draw_center_enabled())
	$F.region_rect = Rect2(96, 0, 96, 96)
	$G.set_region_rect($F.get_region_rect())
	$H.set_v_axis_stretch_mode(NinePatchRect.AXIS_STRETCH_MODE_STRETCH)
	$H.size.y = 106
	$I.set_texture(preload("res://club.svg"))
	$I.region_rect = Rect2()
	var swatch := NinePatchRect.new()
	swatch.texture = $A.get_texture()
	swatch.region_rect = $A.region_rect
	swatch.region_rect.position.x = 96
	swatch.position = Vector2(468, 20)
	swatch.size = Vector2(172, 35)
	swatch.patch_margin_left = $A.get_patch_margin(SIDE_LEFT)
	swatch.patch_margin_top = 32
	swatch.patch_margin_right = 32
	swatch.patch_margin_bottom = 32
	swatch.axis_stretch_horizontal = $B.get_h_axis_stretch_mode()
	swatch.axis_stretch_vertical = $H.get_v_axis_stretch_mode()
	add_child(swatch)
