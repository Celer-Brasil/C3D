extends Node2D

var enters := 0
var exits := 0
var ticks := 0

func _process(_delta):
	ticks += 1

func _enter(_area):
	enters += 1

func _exit(_area):
	exits += 1

func change(option: int):
	ticks = 0
	set_process(option % 2 == 0)
	if option == 4:
		$Group.process_mode = Node.PROCESS_MODE_INHERIT
	else:
		$Group/Target.set_disable_mode(option % 3)
		$Group.process_mode = Node.PROCESS_MODE_DISABLED

func status() -> int:
	var tree = get_tree()
	var value: int = $Group/Target.get_disable_mode()
	if tree.current_scene == self and not tree.paused:
		value += 4
	if $Group/Target.can_process():
		value += 8
	if ticks > 0:
		value += 16
	return value
