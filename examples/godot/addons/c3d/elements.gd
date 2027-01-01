@tool
extends RefCounted
## Evaluate the actual addon on an isolated clock. No scene activation, rendering
## or changes to the author's kernel. Sample every civil minute, including the next day's boundary.
const MINUTES := 1440


static func lamp(r, light: DirectionalLight3D, gain: float) -> Dictionary:
	return {"type":"directional","at":[0,0,0],"direction":r._xyz(-light.basis.z),
		"color":light.light_color.to_rgba32()>>8,"power":light.light_energy*gain if light.visible else 0.}


static func sample_day(r, source, path: String) -> Dictionary:
	var query: Dictionary = source._parameters()
	query.dt = 0.
	var probe = source.get_script().new()
	probe.sky_diffuse = source.sky_diffuse
	probe.moon_minimum = source.moon_minimum
	probe.env = Environment.new()
	probe.sun = DirectionalLight3D.new()
	probe.moon = DirectionalLight3D.new()
	probe.fx = probe.Effects.new()
	probe.fx.add_child(probe.fx.rain_mesh)
	for child in [probe.sun,probe.moon,probe.fx]:
		probe.add_child(child)
	var rows := []
	var peak := 1.
	var scale := roundi(source.time_scale*1000.)
	for i in (MINUTES+1 if scale>0 else 1):
		query.hours = source.start_hour+i/60.
		var state: Dictionary = probe.kernel.request(query)
		if not state.has("sky"):
			r.errors.append(path+": "+str(state.get("error","clima inválido")))
			break
		var sky: Dictionary = state.sky
		probe.state = state
		probe.ev = sky.ev
		probe._light_scene(sky,null)
		var day := clampf(sky.daylight,0.,1.)
		var top := Color("101831").lerp(Color("5596d2"),day)
		var haze := Color("222c48").lerp(Color("b9d9ed"),day).lerp(Color("e59870"),sky.warm*day)
		var cloud := clampf(state.cloud_cover,0.,1.)*.82
		var grey := Color("1b2031").lerp(Color("8998ac"),day)
		var ambient: Color = probe.env.ambient_light_color * sqrt(probe.env.ambient_light_energy*source.brightness)
		peak = maxf(peak,maxf(ambient.r,maxf(ambient.g,ambient.b)))
		var wind := Vector2(state.wind_direction[0],state.wind_direction[1])*float(state.wind_speed_ms)
		var storm: bool = state.precipitation_mm_h>=2. or state.weather in ["Blizzard","Thunderstorm","DustStorm"]
		rows.append({"top":top.lerp(grey,cloud).to_rgba32()>>8,"horizon":haze.lerp(grey,cloud).to_rgba32()>>8,
			"ambient":ambient,"sun":lamp(r,probe.sun,source.brightness),
			"moon":lamp(r,probe.moon,source.brightness),"storm":storm,"wind":[wind.x,wind.y],
			"gust":state.gustiness,"rain":state.precipitation_mm_h,"snow":state.snow_fraction})
	probe.free()
	# A single gain keeps the whole day in range, including bright overcast skies.
	for row in rows:
		var color: Color = row.ambient / peak
		row.ambient = color.clamp().to_rgba32()>>8
	return {"gain":peak*peak,"scale":scale,"hour":source.start_hour,"rows":rows} if not rows.is_empty() else {}


static func attach(r, day: Dictionary) -> void:
	var first: Dictionary = day.rows[0]
	r.surroundings.background = first.horizon
	r.surroundings.ambient = first.ambient
	day.sun = r.lights.size()
	for i in r.lights.size():
		if r.lights[i].type=="directional":
			day.sun = i
			break
	if day.sun==r.lights.size():
		r.lights.append(first.sun)
	else:
		r.lights[day.sun]=first.sun
	day.moon = r.lights.size()
	r.lights.append(first.moon)
	r.surroundings.elements = day
