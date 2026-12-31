extends Node

const NEW2 = preload("res://middle/layer2.tscn")
const NEW3 = preload("res://middle/layer3.tscn")
var tick := 0
var first_swap := 7
var gap := 1

func _physics_process(_delta: float) -> void:
	tick += 1
	if tick % 20 == first_swap:
		$Layer2.queue_free()
		$Layer3.queue_free()
	if (tick - gap) % 20 == first_swap:
		add_child(NEW2.instantiate())
		add_child(NEW3.instantiate())
