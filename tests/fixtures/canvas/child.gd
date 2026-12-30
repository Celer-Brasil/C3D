extends Node

func _enter_tree():
	get_parent().record("+" + name)

func _ready():
	get_parent().record("!" + name)

func point(amount: int):
	get_parent().record(name + str(amount))

func listen():
	var original := get_parent()
	await get_tree().create_timer(0.02).timeout
	original.record("unexpected timer")

func _exit_tree():
	get_parent().record("-" + name)
