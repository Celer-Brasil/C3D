extends Node

const NEW2 = preload("res://middle/layer2.tscn")
const NEW3 = preload("res://middle/layer3.tscn")
var tick := 0

func _physics_process(_delta: float) -> void:
	tick += 1
	if tick == 12 or tick == 32:
		$Layer2.queue_free()
		$Layer3.queue_free()
	if tick == 13 or tick == 33:
		add_child(NEW2.instantiate())
		add_child(NEW3.instantiate())
