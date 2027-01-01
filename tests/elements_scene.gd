extends SceneTree
## Reference the addon's normal runtime, including its actual DirectionalLight3Ds.
func _initialize() -> void:
	run.call_deferred()


func run() -> void:
	var folder := OS.get_cmdline_user_args()[0]
	var stage := Node3D.new()
	var env := WorldEnvironment.new()
	env.name = "Environment"
	env.environment = Environment.new()
	var sun := DirectionalLight3D.new()
	sun.name = "Sun"
	stage.add_child(env)
	stage.add_child(sun)
	var live := Elements3D.new()
	live.external_clock = true
	stage.add_child(live)
	root.add_child(stage)
	for mode in ["Auto","Thunderstorm","Snow"]:
		var scene = load("res://bioma.tscn").instantiate()
		var source: Elements3D = scene.find_children("*","Elements3D",false,false)[0]
		scene.name = "Clima"
		source.start_hour = 8.
		source.time_scale = 0. if mode=="Snow" else 1800.
		source.weather = mode
		source.weather_seed = 19
		source.brightness = 1.15
		var exporter = load("res://addons/c3d/exporter.gd").new()
		var data: Dictionary = exporter.extract(scene)
		if not exporter.errors.is_empty() or not source.state.is_empty():
			printerr(exporter.errors)
			quit(1)
			return
		var out := FileAccess.open(folder+"/"+mode+".json",FileAccess.WRITE)
		out.store_string(JSON.stringify(data,"",true,true))
		out.close()
		live.weather_seed = source.weather_seed
		live.hours = source.start_hour
		live.brightness = source.brightness
		live.kernel.request({"op":"reset"})
		live.force_weather(mode)
		out = FileAccess.open(folder+"/"+mode+".bin",FileAccess.WRITE)
		for i in (1440 if source.time_scale else 30):
			live.hours = 8.+i/60. if source.time_scale else 8.
			live.advance(0.)
			var values := [fposmod(live.hours,24.),live.wind.x,live.wind.y,live.rain,live.snow]
			for light in [sun,live.moon]:
				var dir: Vector3 = -light.global_basis.z
				var intensity: float = light.light_energy*live.brightness if light.visible else 0.
				var color: Color = light.light_color
				values.append_array([-dir.z,-dir.x,dir.y,color.r*color.r*intensity,
					color.g*color.g*intensity,color.b*color.b*intensity])
			var tint := live.env.ambient_light_color * sqrt(live.env.ambient_light_energy*live.brightness)
			values.append_array([tint.r*tint.r,tint.g*tint.g,tint.b*tint.b])
			for f in values:
				out.store_float(f)
		out.close()
		scene.free()
	stage.free()
	quit()
