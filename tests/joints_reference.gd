extends SceneTree
func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var scene = load("res://world.tscn").instantiate()
	root.add_child(scene)
	var servers = [_server(PhysicsServer2D,2),_server(PhysicsServer3D,3)]
	# physics_frame precedes the scene callback. process_frame observes the
	# same completed callback as tree.step() at the project's fixed rate.
	for i in range(1,106):
		await physics_frame
		await process_frame
		assert(scene.tick == i)
		if i in [1,2,8,20,26,27,28,43,46,47,48,55,60,74,79,80,81,82,90,105]:
			print("ADV ",JSON.stringify({
				"servers":servers if i == 1 else null,
				"tick":scene.tick,"spaces":scene.spaces,"configured":scene.configured,"cleared":scene.cleared,
				"y2":scene.get_node("Drop").position.y,"y3":scene.get_node("Load").position.y,
				"vy2":scene.get_node("Drop").linear_velocity.y,"vy3":scene.get_node("Load").linear_velocity.y,
				"rotor":scene.get_node("Rotor").angular_velocity,
				"bar":scene.get_node("Bar").angular_velocity.z
			}))
	quit()

func _value(v):
	if v is Vector2:
		return [v.x,v.y]
	if v is Vector3:
		return [_value(v.x),_value(v.y),_value(v.z)]
	if v is float and is_inf(v):
		return "inf" if v > 0 else "-inf"
	return v

func _server(s,dim):
	var body = s.body_create()
	var area = s.area_create()
	var result = {
		"mode":s.body_get_mode(body),
		"masks":[s.body_get_collision_layer(body),s.body_get_collision_mask(body),
			s.area_get_collision_layer(area),s.area_get_collision_mask(area)],
		"body":[],"area":[],"states":[],"changes":[]
	}
	for k in 10:
		result.body.append(_value(s.body_get_param(body,k)))
	for k in range(1,5):
		result.states.append(_value(s.body_get_state(body,k)))
	for k in range(10 if dim == 2 else 14):
		result.area.append(_value(s.area_get_param(area,k)))
	s.area_set_param(area,2,Vector2(4,-3) if dim == 2 else Vector3(4,-3,0))
	for point in [true,false]:
		s.area_set_param(area,3,point)
		result.changes.append(_value(s.area_get_param(area,2)))
	if dim == 3:
		for k in range(10,14):
			s.area_set_param(area,k,[12.5,Vector3(1,2,3),Vector3(0,4,-3),0.75][k-10])
			result.changes.append(_value(s.area_get_param(area,k)))
	for mode in [0,1,3,2]:
		s.body_set_mode(body,mode)
		result.changes.append([s.body_get_mode(body),s.body_get_state(body,3)])
	s.free_rid(body)
	s.free_rid(area)
	return result
