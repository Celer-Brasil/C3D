extends Control
var out := []
var hits := 0
var checked := false
enum State { IDLE, RUN }
const PTS := [Vector2(1, 2), Vector2(3, 4)]
const CFG := {"hp": 10, "name": "hero", "tags": ["a", "b"]}
const K := 3
signal fired(a: int, b: String)
@export var speed := 10.0
@export var names: Array[String] = []
@onready var label := $Label as Label
var dic := {"a": 1}
var arr := [1, 2, 3]
var brr := [3, 1, 2]
var v2 := Vector2(1, 2)
var vi := Vector2i(3, 4)
var s := "abc"

func hit():
	hits += 1

func is_odd(x: int) -> bool:
	return x % 2 == 1

func _ready() -> void:
	out.append(str(randi() >= 0))
	randomize()
	out.append(str(INF > 1.0))
	out.append(str(NAN != NAN))
	out.append(str(Vector2i(3, 4).x + vi.y))
	out.append(str(int((vi + Vector2i(1, 1)).length())))
	out.append(str(v2 + Vector2(1, 1)))
	out.append(str(int((v2 + Vector2(1, 1)).x)))
	out.append("%s-%d" % [s, K])
	out.append("{0}-{1}".format(["x", 1]))
	out.append(s.substr(1, 2))
	out.append(str(s.length()))
	out.append(str(12) + "!")
	out.append(str(int("12") + int(float("1.5"))))
	out.append(str(typeof(s) == TYPE_STRING))
	out.append(str(range(3).size()))
	var n := 0
	for i in range(3):
		n += i
	out.append(str(n))
	var t := {}
	t["k"] = 1
	out.append(str(t.size()))
	var keys := 0
	for k in dic:
		keys += 1
	out.append(str(keys))
	out.append(str(arr.map(func(x): return x * 2)[2]))
	out.append(str(arr.filter(func(x): return x > 1).size()))
	out.append(str(arr.reduce(func(a, b): return a + b, 0)))
	brr.sort()
	out.append(str(brr[0]) + str(brr[2]))
	out.append(str(arr.find(2)))
	out.append(str(arr.max()))
	out.append(str(arr.slice(1).size()))
	out.append(str(arr.duplicate().size()))
	out.append(str(arr.duplicate()[0]))
	out.append(str(dic.get("a", 0)))
	out.append(str(dic.has("a")))
	out.append(str(dic.keys().size()))
	out.append(match_const())
	out.append(match_array())
	out.append(match_dict())
	out.append(str((K as float) / 2 == 1.5))
	out.append(str(label is Label and label.text.length() == 2))
	set_deferred("position", Vector2(1, 2))
	out.append("1")
	call_deferred("hit")
	out.append(str(hits))
	var tw := create_tween()
	tw.tween_property(self, "position", Vector2(5, 5), 0.2)
	out.append(str(tw != null))
	out.append(str(get_tree().paused))
	out.append(str(Engine.physics_ticks_per_second))
	out.append(str(Time.get_ticks_msec() >= 0))
	out.append(str(OS.has_feature("pc")))
	out.append(str(OS.has_feature("celeros")))
	out.append(str(get_viewport_rect().size.x > 0))
	out.append(str(label.get_node("..") == self))
	var lb := Label.new()
	lb.text = "x"
	add_child(lb)
	out.append(str(get_child_count()))
	out.append(str(%Label.text.length()))
	out.append(str(int($Hero.position.distance_to(Vector2(0, 0)) / 100)))
	out.append(str(([1, 2] + [3]).size()))
	out.append(str(7 / 2))
	out.append(str(7.0 / 2 == 3.5))
	out.append(str(-7 / 2))
	out.append(str(7 % 3))
	out.append(str(-7 % 3))
	var i := 0
	while i < 3:
		i += 1
	out.append(str(i))
	out.append(str(loops()))
	out.append(str(typeof(self.get("position")) == TYPE_VECTOR2))
	self.set("position", Vector2(2, 2))
	out.append(str(int(position.x)))
	out.append(str(has_method("hit")))
	out.append(str(get_node_or_null("Nope") == null))
	out.append(str(find_child("L*") != null))
	fired.connect(func(a, b): hits += a)
	out.append("1")
	emit_signal("fired", 2, "a")
	out.append(str(hits))
	out.append(str(is_instance_valid(label)))
	out.append(JSON.stringify({"a": 1}))
	out.append(str(int(JSON.parse_string("{\"a\":1}").a)))
	out.append(JSON.stringify({"b": 1.0, "a": [1, "x", true, null, {"c": 2.5}], "e": "q\"r"}))
	out.append(JSON.stringify({"a": 1, "b": [2]}, "  "))
	out.append(JSON.stringify({"b": 1.0, "a": 2}, "", false))
	var doc = JSON.parse_string("[1, 2.5, {\"n\": \"a\\u00e9\", \"t\": false, \"z\": null, \"e\": 1.5e2}]")
	out.append(str(typeof(doc[0])) + "," + str(doc[1]) + "," + doc[2].n + "," + str(doc[2].t) + "," + str(doc[2].z) + "," + str(doc[2].e))
	out.append(str(JSON.parse_string("{bad")) + "," + str(JSON.parse_string("{\"a\": 1} x")))
	var parser = JSON.new()
	var err = parser.parse("{\"k\": [3]}")
	out.append(str(err) + "," + str(parser.get_data()) + "," + str(parser.parse("{\"k\": }")))
	out.append(str(file_roundtrip()))
	out.append(str(Input.is_action_just_pressed("ui_accept")))
	out.append(str(get_window().size.x > 0))
	out.append(str(int(rotation + K)))
	out.append(str(modulate.a == 1.0))
	out.append(str(absf(Vector2(1, 2).normalized().x - 0.4472136) < 0.001))
	out.append(str(Color.RED.r == 1.0))
	# O APP1 guarda 8 bits por canal: 0.5 vira 128/255.
	out.append(str(absf(Color(1, 0, 0).lerp(Color(0, 0, 1), 0.5).b - 0.5) < 0.01))
	# O operador % como no Godot: flags -, 0 e +, largura, precisão, e erro que devolve o original.
	out.append("%5d|%05d|%-5d|%+d" % [42, 42, 42, 42])
	out.append("%x %X %o %c" % [42, 42, 42, 42])
	out.append("%5.2f|%-7.1f|%+.1f|%08.3f" % [3.14159, 1.5, 1.25, 3.14159])
	out.append("%d" % ["a"])
	out.append("%s %s" % [1])
	out.append("%s" % [1, 2])
	out.append("%5s|%-3s|%5%|" % ["ab", "x"])
	out.append("%.0f %.0f %s %s" % [2.5, 3.5, [1, null], {"k": 2}])
	out.append(str("".is_empty()) + str("a".is_empty()) + str([].is_empty()))
	var sk := {1: "a"}
	out.append(str(sk.has(1)) + str(sk.has(1.0)) + str([2].has(2.0)) + str(1 in sk) + str(1.0 in sk))
	out.append(str([1, 2, 3, 4].filter(is_odd)) + str([2, 4].any(is_odd)) + str([2, 3].any(is_odd)))
	out.append(str(Rect2(0, 0, 10, 10).has_point(Vector2(1, 1))))
	out.append(str(Vector2i(1, 1) in [Vector2i(1, 1)]))
	out.append(str(1 in [1, 2]))
	out.append(str(not (K in [1, 2])))
	var a := 1
	var b := 2 if K == 3 else 3
	out.append(str(a + b))
	var l := func(x): return x + 1
	out.append(str(l.call(1)))
	out.append(str([1, 2, 3].back()))
	out.append("a" + str(null))
	out.append(str(arr))
	out.append(str(Vector2i(1, 2) * 3))
	out.append(str(Vector2(1.5, 2.5) == Vector2(1.5, 2.5)))
	var mixed := [1, "a", true, Vector2(1, 1)]
	out.append(str(mixed[3].y))
	out.append(str(str(1.0)))
	out.append(str(round(2.5)) + "," + str(round(-2.5)))
	out.append(str([1, 2, 3].slice(1, 3)))
	var d2 := {"x": 1}
	d2["y"] = 2
	out.append(str(d2.size()))
	out.append(str("a,b".split(",").size()))
	out.append(str("b" in "abc"))
	out.append(str(State.RUN) + str(State.IDLE))
	out.append(str(speed > 9.0))
	names.append("z")
	out.append(str(names.size()))
	out.append(str(label.text))
	out.append(str(typeof(arr) == TYPE_ARRAY and typeof(dic) == TYPE_DICTIONARY))
	out.append(str(int(speed)) + str(int(K)))
	out.append(str(1 == 1.0 and "1" != str(1)))
	out.append(str([1, 2, 3].has(2)))
	out.append(str("abc".begins_with("ab") and "abc".ends_with("bc")))
	out.append(str("a,b,c".replace(",", "-")))
	out.append(str("Hello".to_upper() + "World".to_lower()))
	out.append(str("  x ".strip_edges()))
	out.append(str("x=5".split("=")[1].to_int() + 1))
	out.append(str(maxi(2, K)) + str(mini(2, K)))
	out.append(str(abs(-3) + absi(-4)))
	out.append(str(typeof(State) == TYPE_DICTIONARY))
	out.append(str(State.RUN) + str(CFG.hp) + str(CFG.tags[1]) + str(PTS[1].y))
	out.append(str(CFG.keys()[1]) + str(State.values()[1]) + str(PTS.size()))
	out.append(str(CFG) + str(CFG.tags) + str(PTS[0]) + str(PTS) + str(CFG.name.begins_with("he")))
	out.append(str(Engine.physics_ticks_per_second) + str(Engine.time_scale))
	out.append(str(2 ** 10))
	out.append(str(true and false or true))
	out.append(str(not false))
	out.append(str([1, 2, 3].pick_random() in [1, 2, 3]))
	out.append(str(vi.x))
	out.append(str(Vector2i(1, 2).y))
	out.append(str(int(Vector2(3, 4).length())))
	out.append(str(Vector2(3, 4).length_squared()))
	out.append(str(int(PI)))
	out.append(str(int(TAU / 2)))
	out.append(str(Vector2.RIGHT.x) + str(Vector2.UP.y))
	out.append(str(Color.BLUE.b))
	out.append(str(int(Color8(1, 2, 3).g)))

func loops() -> int:
	var last := 0
	for i in range(5):
		if i == 2:
			continue
		if i == 4:
			break
		last = i
	return last

func match_const() -> String:
	match K:
		1:
			return "um"
		3:
			return "tres"
		_:
			return "outro"

func match_array() -> String:
	match [1, 2]:
		[1, ..]:
			return "comeca1"
		_:
			return "outro"

func match_dict() -> int:
	match {"a": 5}:
		{"a": var x}:
			return x
		_:
			return 0

func file_roundtrip() -> String:
	var f := FileAccess.open("user://x.txt", FileAccess.WRITE)
	f.store_string("oi")
	f.close()
	var g := FileAccess.open("user://x.txt", FileAccess.READ)
	var t := g.get_as_text()
	g.close()
	return t

func _process(_delta: float) -> void:
	if checked:
		return
	checked = true
	out.append("deferred:" + str(hits))
	out.append("pos:" + str(int(position.x)) + "," + str(int(position.y)))
