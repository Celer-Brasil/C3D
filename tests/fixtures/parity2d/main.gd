extends Node2D

const SALA := 7
var trace := []
var frame := 0
var hits := 0
var loops := 0
var changed := 0


func _ready() -> void:
	var box := $Box
	var health := $Health
	health.value_changed.connect(_on_health)
	$Energy.value_changed.connect(_on_energy)
	trace.append(["math", floor(1.7), round(2.5), round(-2.5), pow(2, 10), remap(5, 0, 10, 0, 100), smoothstep(0.0, 1.0, 0.5), snapped(7.0, 5.0), rad_to_deg(PI), wrapf(370.0, 0.0, 360.0)])
	var r := randf_range(1.0, 2.0)
	trace.append(["rand", r >= 1.0 and r < 2.0, randi() % 6 >= 0])
	var s := "Ola Mundo"
	trace.append(["str", s.substr(0, 3), s.begins_with("Ola"), s.ends_with("ndo"), s.to_int(), "ab".repeat(3), s.replace("Mundo", "C3D"), "{0}-{1}".format(["a", "b"]), "7".pad_zeros(3), s.find("o"), s.rfind("o"), "abab".count("ab"), s.length()])
	var d := {"a": 1, "b": 2}
	var keys := []
	for k in d:
		keys.append(k)
	trace.append(["dict", keys, d.size(), d.values(), d.is_empty()])
	d.erase("a")
	trace.append(["dict2", d.size(), d.has("a")])
	trace.append(["range", range(3), range(2, 5)])
	# Como no Godot 4: int por int da divisao inteira; com um float, real.
	var cols: int = 3
	var plain = 7
	var total := 0
	for k in 5:
		total += k / 2
	trace.append(["intdiv", 5 / 2, -7 / 2, 7 % 3, -7 % 3, 9 / 2.0, 9.0 / 2, 9 / cols, 9 / plain, total,
		len([1, 2, 3]) / 2, _kind(1), _kind(4), _kind(9), _kind("x")])
	trace.append(["intdiv2", _ratio(2), _par(10)])
	var aq := 5
	var af := 2.0
	var aw := 7
	aq /= 2
	af /= 2
	aw %= 3
	trace.append(["augdiv", aq, af, aw])
	trace.append(["lambda", [1, 2, 3].filter(func(x): return x > 1)])
	print("pontos", 3, Vector2(1.5, 2.0))
	trace.append(["engine", get_physics_process_delta_time(), Time.get_ticks_msec() >= 0, OS.has_feature("pc"), OS.has_feature("celeros")])
	trace.append(["const", TextureRect.STRETCH_KEEP_ASPECT_COVERED, TextureProgressBar.FILL_LEFT_TO_RIGHT, Node.PROCESS_MODE_ALWAYS, SIDE_LEFT, Color.RED])
	$Box.set_process(false)
	$Box.set_physics_process(false)
	trace.append(["node", $Box.is_processing(), $Box.is_physics_processing(), find_child("E*").name, find_child("H*").name, find_child("Z*") == null])
	set_meta("nivel", 3)
	trace.append(["meta", get_meta("nivel"), has_meta("nivel"), get_meta("x", -1)])
	remove_meta("nivel")
	trace.append(["meta2", has_meta("nivel")])
	$Energy.value = 50
	$Hero.frame = 2
	var tw := create_tween()
	tw.set_parallel(true)
	tw.tween_property(box, "position", Vector2(120, 60), 0.5)
	tw.tween_property(health, "value", 100.0, 0.5)
	tw.chain().tween_interval(0.25)
	tw.tween_callback(func(): print("fim"))
	tw.finished.connect(_fin)
	var curve := create_tween().set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	curve.tween_property($Box, "rotation", 1.0, 0.5)
	var loop := create_tween().set_loops(3)
	loop.tween_property($Hero, "rotation", 1.0, 0.1)
	loop.loop_finished.connect(_loop)
	loop.finished.connect(_fin)
	await tw.finished
	trace.append(["await", box.position, health.value, tw.is_valid()])


func _kind(k) -> String:
	match k:
		1, 2:
			return "baixo"
		SALA, 9, "x":
			return "sala"
		_:
			return "outro"


func _ratio(n):
	# Um float em qualquer lado da conta leva o resultado ao float.
	return 9 / (n * 1.0)


func _par(n):
	# Sem tipo dos dois lados: decide pelo valor, como o Variant do Godot.
	return n / 2


func _loop(n: int) -> void:
	loops += 1


func _fin() -> void:
	hits += 1


func _on_health(v: float) -> void:
	changed += 1


func _on_energy(v: float) -> void:
	trace.append(["energy", v])


func _process(delta: float) -> void:
	frame += 1
	if frame == 6 or frame == 10 or frame == 30 or frame == 60:
		trace.append(["t%d" % frame, $Box.position, $Box.rotation, $Health.value, changed, hits, loops, $Hero.rotation])
