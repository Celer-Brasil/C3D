extends SceneTree

var hud: CanvasLayer
var trace := []

func _initialize() -> void:
	run.call_deferred()

func sample() -> void:
	trace.append([hud.presses, hud.releases, hud.get_node("Group/Jump").is_pressed(),
		hud.get_node("Group/Shoot").is_pressed(), Input.is_action_pressed("jump"),
		Input.get_action_strength("shoot"), Input.get_action_strength("east"),
		Input.get_vector("west", "east", "north", "south").x,
		hud.jumps, hud.stops, hud.actions, hud.propagated])

func touch(x: int, y: int, kind := 1) -> void:
	var event: InputEvent
	if kind == 2:
		event = InputEventScreenDrag.new()
	else:
		event = InputEventScreenTouch.new()
		event.pressed = kind == 1
	event.position = Vector2(x,y)
	root.push_input(event, true)
	sample()

func run() -> void:
	hud = load("res://main.tscn").instantiate()
	root.add_child(hud)
	hud.show()
	await process_frame
	sample()
	touch(52,42)
	touch(52,42,0)
	touch(110,80)
	touch(110,80,2)
	touch(260,80,2)
	touch(190,80,2)
	touch(260,80,2)
	touch(260,80,0)
	touch(110,80)
	hud.get_node("Group").hide()
	sample()
	hud.get_node("Group").show()
	touch(110,80,0)
	touch(205,80)
	touch(110,80,2)
	touch(110,80,0)
	touch(470,80)
	touch(470,80,0)
	touch(110,80)
	var group := hud.get_node("Group")
	var jump := group.get_node("Jump")
	group.remove_child(jump)
	assert(not jump.is_pressed() and not Input.is_action_pressed("jump"))
	group.add_child(jump)
	sample()
	touch(110,80,0)
	touch(600,320)
	touch(630,320,2)
	touch(630,320,0)
	print("TRACE ", JSON.stringify(trace))
	quit()
