extends SceneTree

func _initialize() -> void:
	call_deferred("_drive")

func _drive() -> void:
	var menu: Control = load("res://car_select/car_select.tscn").instantiate()
	root.add_child(menu)
	Input.action_press("accelerate")
	for trial in 3:
		await process_frame
		var preset := "%Night" if trial == 0 else "%Day"
		menu.get_node(preset).button_pressed = true
		menu.get_node("CarContainer/MiniVan").pressed.emit()
		assert(menu.visible and menu.get_node("%LoadingPanel").visible)
		RenderingServer.force_draw(false)
		await process_frame
		var town: Node3D = menu.town
		assert(not menu.visible and town.get_parent() == root)
		var car: VehicleBody3D = town.get_node("InstancePos/car/Body")
		for tick in Engine.physics_ticks_per_second:
			await physics_frame
		await process_frame
		var p := car.global_position
		print("CITY ", town.mood, " ", p.x, " ", p.y, " ", p.z)
		var engine: AudioStreamPlayer3D = car.get_node("EngineSound")
		var ambient: AudioStreamPlayer = town.get_node("AmbientSound")
		assert(engine.playing and not ambient.playing)
		print("AUDIO ", town.mood, " ", engine.pitch_scale, " ", engine.stream.get_length(),
				" ", ambient.stream.get_length(), " ", int(car.get_node("AudioListener3D").is_current()))
		if trial == 0:
			var sun: DirectionalLight3D = town.get_node("DirectionalLight3D")
			var env: Environment = town.get_node("WorldEnvironment").environment
			for mode in [-1, 0, 1, 2, 3]:
				if mode >= 0:
					town.mood = mode
				print("CLIP ", town.mood, " ", ambient.stream.get_length())
				var axis := -sun.global_basis.z
				var mat: ProceduralSkyMaterial = env.sky.sky_material
				print("ENV ", town.mood, " ", mat.sky_top_color.to_rgba32() >> 8, " ",
						mat.sky_horizon_color.to_rgba32() >> 8, " ", mat.ground_bottom_color.to_rgba32() >> 8,
						" ", env.fog_light_color.to_abgr32(), " ", sun.light_color.to_abgr32(), " ",
						sun.light_energy, " ", axis.x, " ", axis.y, " ", axis.z)
			var bar: Range = town.get_node("%Turbometer")
			var label: Label = bar.get_node("Label")
			var anim: AnimationPlayer = town.get_node("%TurboAnimator")
			Input.action_press("boost")
			for i in range(1, 181):
				if i == 121:
					Input.action_release("boost")
				await physics_frame
				if i not in [6, 12, 24, 30, 36, 60, 120, 180]:
					continue
				await process_frame
				print("BOOST ", i / 2, " ", bar.value, " ", car.constant_force.x,
					" ", car.global_position.x, " ", car.global_position.y, " ", car.linear_velocity.x,
					" ", label.rotation, " ", label.get_theme_color("font_color").to_abgr32(),
					" ", label.get_theme_color("font_outline_color").to_abgr32(), " ", anim.current_animation_position)
			anim.play("TURBO")
			for ms in [0, 25, 50, 100, 125, 200, 250, 290, 300, 325]:
				anim.seek(ms / 1000.0, true)
				print("KEY ", ms, " ", label.rotation, " ", label.get_theme_color("font_color").to_abgr32(),
					" ", label.get_theme_color("font_outline_color").to_abgr32())
			anim.play("Idle")
			var meter: Button = town.get_node("%Speedometer")
			for unit in 4:
				for speed in [0.0, 3.0, 6.0, 12.25, 24.0, 60.0]:
					car.linear_velocity = Vector3(speed, 0, 0)
					meter._process(0.0)
					print("HUD ", meter.text, " %08x" % meter.get_theme_color("font_color").to_abgr32())
				if unit < 3:
					meter.pressed.emit()
		town.get_node("%Back").pressed.emit()
		await process_frame
		assert(menu.visible and not is_instance_valid(town))
	# The dummy audio driver drains on its own wall clock even with --fixed-fps.
	menu.queue_free()
	for i in 16:
		OS.delay_msec(10)
		await process_frame
	quit()
