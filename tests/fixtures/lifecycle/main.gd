extends Node2D

var trace := []
var done := false
var siblings := []

func record(value):
	trace.append(value)

func leaving(label):
	record(label)
	record(is_instance_valid(siblings[0]))
	record(is_instance_valid(siblings[11]))
	record($Left.get_child_count())

func _ready():
	var left := Node2D.new()
	left.name = "Left"
	left.position = Vector2(30, 10)
	add_child(left)
	var right := Node2D.new()
	right.name = "Right"
	right.position = Vector2(10, 30)
	left.add_sibling(right)
	var item := Node2D.new()
	item.position = Vector2(14, 25)
	left.add_child(item)
	record(left.is_ancestor_of(item))
	record(item.is_ancestor_of(left))
	record(left.is_ancestor_of(left))
	item.reparent(right)
	record(item.position.x)
	record(item.position.y)
	record(item.global_position.x)
	record(item.global_position.y)
	item.reparent(left, false)
	record(item.global_position.x)
	record(item.global_position.y)
	var viewport_size = get_viewport().get_visible_rect().size
	viewport_size.x = 5
	record(get_viewport_rect().size.x != 5)
	var box = get_viewport_rect()
	box.size.y = 4
	record(get_viewport().get_visible_rect().size.y != 4)
	for i in range(16):
		var node := Node.new()
		node.name = "Child" + str(i)
		left.add_child(node)
		siblings.append(node)
	siblings[4].tree_exiting.connect(leaving.bind("first"))
	siblings[9].tree_exiting.connect(leaving.bind("second"))
	siblings[9].tree_exited.connect(record.bind("out"))
	var insert := Node.new()
	insert.name = "Keep"
	siblings[12].add_sibling(insert)
	record(insert.get_index())
	for n in siblings:
		n.queue_free()
	siblings[1].queue_free()
	record(siblings[0].is_queued_for_deletion())
	record(left.get_child_count())
	await get_tree().process_frame
	await get_tree().process_frame
	record(is_instance_valid(siblings[9]))
	record(is_instance_valid(siblings[15]))
	record(left.get_child_count())
	record(left.get_child(-1).name)
	record(insert.get_index())
	var outer := Node.new()
	var inner := Node.new()
	outer.add_child(inner)
	left.add_child(outer)
	outer.queue_free()
	inner.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
	record(is_instance_valid(inner))
	record(left.get_child_count())
	right.child_entered_tree.connect(added)
	right.child_exiting_tree.connect(removed)
	right.child_order_changed.connect(record.bind("order"))
	var a := Node.new()
	a.name = "A"
	a.tree_entered.connect(record.bind("entered"))
	a.ready.connect(record.bind("ready"))
	a.tree_exiting.connect(record.bind("exiting"))
	a.tree_exited.connect(record.bind("exited"))
	var b := Node.new()
	b.name = "B"
	right.add_child(a)
	right.add_child(b)
	right.move_child(b, 0)
	b.queue_free()
	a.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
	record(right.get_child_count())
	var branch := Node.new()
	branch.name = "Branch"
	var leaf := Node.new()
	leaf.name = "Leaf"
	branch.child_exiting_tree.connect(removed)
	branch.child_entered_tree.connect(added)
	leaf.tree_exited.connect(record.bind("leaf gone"))
	branch.tree_exited.connect(record.bind("branch gone"))
	branch.add_child(leaf)
	right.add_child(branch)
	right.remove_child(branch)
	branch.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
	done = true

func added(node):
	record("+" + node.name)
	record(node.get_index())

func removed(node):
	record("-" + node.name)
	record(node.is_inside_tree())
