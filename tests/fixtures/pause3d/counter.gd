extends Node

var idle_count := 0
var physics_count := 0
var inputs := 0
var unhandled := 0
var weight := 0.0

func _ready():
	create_tween().tween_property(self, "weight", 1.0, 0.12)

func _process(_delta):
	idle_count += 1

func _physics_process(_delta):
	physics_count += 1

func _input(event):
	if event is InputEventScreenTouch and event.pressed:
		inputs += 1

func _unhandled_input(event):
	if event is InputEventScreenTouch and event.pressed:
		unhandled += 1
