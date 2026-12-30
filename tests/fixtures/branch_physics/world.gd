extends Node

const NEW2 = preload("res://fresh2.tscn")
const NEW3 = preload("res://fresh3.tscn")
var tick := 0

func _physics_process(_delta: float) -> void:
	tick += 1
	if tick == 12 or tick == 32:
		$Fresh2.queue_free()
		$Fresh3.queue_free()
	if tick == 14 or tick == 34:
		add_child(NEW2.instantiate())
		add_child(NEW3.instantiate())
