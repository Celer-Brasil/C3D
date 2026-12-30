extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var scene = load("res://world.tscn").instantiate()
	root.add_child(scene)
	for tick in range(1,61):
		await physics_frame
		await process_frame
		assert(scene.tick == tick)
		var state = {"Bob":[scene.get_node("Bob").position.y,scene.get_node("Bob").linear_velocity.y]}
		for name in ["Slide","Cone","Swing","Limit","Linear","Angular","Elastic"]:
			var b = scene.get_node(name)
			state[name] = [b.position.x,b.position.y,b.linear_velocity.x,b.linear_velocity.y,
				b.rotation.x,b.rotation.z,b.angular_velocity.x,b.angular_velocity.z]
		print("STEP ",JSON.stringify(state))
	for shape in [0,1,2]:
		for args in [[70,100,0,65],[90,100,0,0],[90,100,PI/2,0],[90,94,0,0],
			[70,120,0,65],[100,100,0,40],[70,100,PI/2,60]]:
			args.append(shape)
			print("CASE ",JSON.stringify(["cast2",args,scene.callv("cast2",args)]))
	for args in [[9.02,0,0.4,0],[8.8,0,1,0],[8.4,0,2,0],[7,0,9,0],[7,0,28,0],
		[7,0,6,0],[9.4,0,0,0],[9.4,0.6,0,0],[7,2,6,0],[10,0,4,0],
		[10,0,0,6],[10,4,0,-6],[14,0.5,0,0],[16,0.5,0,0],
		[14,3,0,-6],[16,-3,0,6],[19,3,0,-6],[21,-3,0,6]]:
		print("CASE ",JSON.stringify(["cast3",args,scene.callv("cast3",args)]))
	for x in [14,16,19,21,24.2,24.8,25.1,25.4,25.9]:
		for back in [false,true]:
			for sign_y in [-1,1]:
				var args = [x,0,3*sign_y,-3*sign_y,back]
				print("CASE ",JSON.stringify(["ray3",args,scene.callv("ray3",args)]))
	for args in [[70,100],[70,120],[100,100]]:
		print("CASE ",JSON.stringify(["node2",args,scene.callv("node2",args)]))
	for args in [[7,0],[7,2],[10,0]]:
		print("CASE ",JSON.stringify(["node3",args,scene.callv("node3",args)]))
	quit()
