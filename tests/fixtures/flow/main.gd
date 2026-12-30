extends Control

var done := false
var trace := []


func sample():
	var body = $View/Body
	trace.append(body.get_line_count())
	trace.append(body.size.x)
	trace.append(body.size.y)
	trace.append($View.scroll_vertical)


func _ready():
	await get_tree().process_frame
	await get_tree().process_frame
	await get_tree().process_frame
	sample()
	$View.size = Vector2(452, 160)
	await get_tree().process_frame
	await get_tree().process_frame
	await get_tree().process_frame
	sample()
	$View/Body.text = "Água\n\nIlha\n"
	await get_tree().process_frame
	await get_tree().process_frame
	sample()
	$View/Body.autowrap_mode = 1
	$View/Body.text = "UmaPalavraMuitoCompridaSemQualquerEspaçoEntreAsLetras"
	$View.size = Vector2(156, 86)
	await get_tree().process_frame
	await get_tree().process_frame
	await get_tree().process_frame
	sample()
	$View.scroll_vertical = 900
	await get_tree().process_frame
	await get_tree().process_frame
	sample()
	$View/Body.text = "Ilha"
	await get_tree().process_frame
	await get_tree().process_frame
	await get_tree().process_frame
	sample()
	done = true
