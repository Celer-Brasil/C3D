extends Control

signal ping(value: int)
signal pair(x: int, y: int)
var trace: Array = []
var done := false

func record(value):
	trace.append(value)

func once(value, label):
	record(label + str(value))
	ping.emit(90)

func receive_pair():
	var args = await pair
	record(args[0] + args[1])

func loop_test():
	var total := 0
	for i in range(1, 5):
		if i == 2:
			continue
		await get_tree().process_frame
		total += i
	while total < 12:
		total += 1
		await get_tree().physics_frame
		if total == 10:
			break
	return total

func _ready():
	$Second.add_to_group("team")
	get_tree().call_group("team", "point", 3)
	record(get_tree().get_first_node_in_group("team").name)
	$First.remove_from_group("team")
	record(get_tree().get_node_count_in_group("team"))
	var child = $Second
	remove_child(child)
	add_child(child)
	ping.connect(once.bind("once"), CONNECT_ONE_SHOT)
	ping.emit(1)
	ping.connect(record)
	record(ping.is_connected(record))
	ping.emit(2)
	ping.disconnect(record)
	record(ping.is_connected(record))
	receive_pair()
	pair.emit(5, 6)
	ping.connect(record, CONNECT_DEFERRED | CONNECT_ONE_SHOT)
	ping.emit(3)
	record("before")
	call_deferred("record", "after")
	await get_tree().create_timer(0.05).timeout
	$Clock.start()
	await $Clock.timeout
	$Clock.start()
	await $Clock.timeout
	record("twice")
	var timer := Timer.new()
	timer.one_shot = true
	add_child(timer)
	timer.start(0.05)
	await timer.timeout
	timer.queue_free()
	var result = await loop_test()
	record(result)
	child.listen()
	ping.connect(child.point)
	child.queue_free()
	await get_tree().process_frame
	record(is_instance_valid(child))
	record(get_tree().get_nodes_in_group("team").size())
	ping.emit(55)
	await get_tree().create_timer(0.04).timeout
	var expected = ["+First", "+Second", "!First", "!Second", "First3", "Second3", "First", 1, "-Second", "+Second", "once1", true, 2, false, 11, "before", 3, "after", "clock", "twice", 10, "-Second", false, 0]
	$Report.text = "C3D    " + ("OK" if trace == expected else "FAIL") + "    " + str(trace.size())
	done = true
