extends Control

var trace := []
var done := false

func _ready():
	$Left.get_node("%Score").text = "left"
	$Right.get_node("%Score").text = "right"
	trace.append(%Score.text)
	trace.append($Left/Score.text)
	trace.append($Right/Score.text)
	trace.append($Right/Reader.get_node("%Score").text)
	trace.append(get_node("%Left/%Score/Caption").text)
	trace.append(get_node("Right/%Score").text)
	trace.append($Left.get_node("../%Score").text)
	trace.append($Right.get_node("%Left/%Score").text)
	trace.append(has_node("%Left/%Score"))
	trace.append(has_node("%Missing"))
	trace.append(has_node(""))
	trace.append(get_node_or_null("Right/Absent") == null)
	trace.append($Right.get_node_or_null("%Score").text)
	trace.append($Left.get_child_count())
	trace.append($Right/Score.get_parent().name)
	trace.append(is_ancestor_of($Left/Reader))
	trace.append($Left.is_ancestor_of($Right))
	trace.append($Left.is_ancestor_of($Left))
	var detached = $Left
	remove_child(detached)
	trace.append(detached.is_inside_tree())
	trace.append(has_node("%Left"))
	add_child(detached)
	trace.append(detached.is_inside_tree())
	trace.append(has_node("%Left"))
	trace.append(detached.get_node("%Score").text)
	trace.append($Right.get_node("%Score").text)
	trace.append($Right/Score.is_queued_for_deletion())
	$Right/Score.queue_free()
	trace.append($Right/Score.is_queued_for_deletion())
	trace.append($Right.get_node("%Score").text)
	done = true
