@tool
extends VBoxContainer

# Opções da cena podem ir para o repositório. Os caminhos dos executáveis
# pertencem ao editor local e nunca são lidos de um arquivo do projeto.
const Exporter = preload("exporter.gd")
const RENDERERS := ["", "mobile", "gl_compatibility"]
const SCALES := [2, 4, 6, 8]
var budget := HBoxContainer.new()
var geometry := HBoxContainer.new()
var triangles := SpinBox.new()
var custom_buffer := CheckBox.new()
var raster := SpinBox.new()
var nodes := SpinBox.new()
var bullet := SpinBox.new()
var resolution := OptionButton.new()
var wheel_fit := CheckBox.new()
var fast := CheckBox.new()
var profile := CheckBox.new()
var compact := CheckBox.new()
var sd_assets := CheckBox.new()
var instance_options := {}
var tools := GridContainer.new()
var paths := {}
var buttons: Array[Button] = []
var original := ""


func _ready() -> void:
	add_theme_constant_override("separation", 8)
	add_child(budget)
	budget.add_theme_constant_override("separation", 12)
	for item in [[nodes, "Nós", 1, 768], [bullet, "Bullet", 512, 1536]]:
		var spin: SpinBox = item[0]
		spin.prefix = item[1]
		spin.min_value = item[2]
		spin.max_value = item[3]
		spin.step = 1
		spin.value = spin.max_value
		spin.custom_minimum_size.x = (180 if spin == bullet else 120) * EditorInterface.get_editor_scale()
		budget.add_child(spin)
	bullet.suffix = "KiB"
	nodes.tooltip_text = "Limite de nós 3D, incluindo os criados por scripts."
	bullet.tooltip_text = "Reserva para a física 3D. Reduza somente após medir o pico de uso."
	for factor in SCALES:
		resolution.add_item("3D ×%d" % factor)
	resolution.tooltip_text = "Ampliação do quadro 3D. Valores maiores reduzem a resolução interna."
	budget.add_child(resolution)
	fast.text = "Pintura rápida"
	fast.tooltip_text = "Otimiza o rasterizador 3D e pode aumentar o tamanho do módulo."
	budget.add_child(fast)
	profile.text = "Medir tempos"
	profile.tooltip_text = "Registra tempos de física, desenho e interface no log da S31."
	budget.add_child(profile)
	compact.text = "Modo compacto"
	compact.tooltip_text = "APP1 3D com otimização de link, 384 valores de coleções e dois textos longos. Teste o pico de uso do jogo."
	budget.add_child(compact)
	add_child(geometry)
	geometry.add_theme_constant_override("separation", 12)
	triangles.prefix = "Triângulos"
	triangles.tooltip_text = "Orçamento simultâneo antes da projeção."
	geometry.add_child(triangles)
	custom_buffer.text = "Limitar após recorte"
	custom_buffer.tooltip_text = "Reserva separada para o rasterizador. Confira os descartes com Medir tempos."
	geometry.add_child(custom_buffer)
	geometry.add_child(raster)
	for spin: SpinBox in [triangles, raster]:
		spin.min_value = 5000 if spin == triangles else 1024
		spin.max_value = 16000
		spin.step = 2
		spin.value = 5000
		spin.custom_minimum_size.x = (210 if spin == triangles else 120) * EditorInterface.get_editor_scale()
	raster.editable = false
	custom_buffer.toggled.connect(func(on: bool): raster.editable = on)
	sd_assets.text = "Carregar recursos 3D do microSD"
	sd_assets.tooltip_text = "Guarda malhas, colisões, animações e interface fora do módulo. Requer firmware APP1 com suporte a assets.bin."
	add_child(sd_assets)
	wheel_fit.text = "Ajustar pneus ao piso"
	wheel_fit.tooltip_text = "Reposiciona só a malha das rodas pela suspensão para reduzir a interseção com o piso no APP1."
	add_child(wheel_fit)
	tools.columns = 3
	add_child(tools)
	_tool_path("C3D_ROOT", "Pasta da C3D", EditorFileDialog.FILE_MODE_OPEN_DIR)
	_tool_path("GDNC", "Compilador GDNC", EditorFileDialog.FILE_MODE_OPEN_FILE)
	tools.hide()


func _tool_path(variable: String, title: String, mode: EditorFileDialog.FileMode) -> void:
	var label := Label.new()
	label.text = title
	tools.add_child(label)
	var line := LineEdit.new()
	paths[variable] = line
	line.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	line.placeholder_text = "Detecção automática"
	line.text = Exporter.local_tool(variable)
	line.tooltip_text = "Caminho local. A variável %s tem prioridade." % variable
	line.editable = OS.get_environment(variable).is_empty()
	tools.add_child(line)
	var button := Button.new()
	button.text = "Escolher…"
	button.disabled = not line.editable
	buttons.append(button)
	tools.add_child(button)
	var picker := EditorFileDialog.new()
	picker.file_mode = mode
	picker.access = EditorFileDialog.ACCESS_FILESYSTEM
	add_child(picker)
	button.pressed.connect(func(): picker.popup_centered_ratio(0.7))
	picker.dir_selected.connect(func(path: String): line.text = path)
	picker.file_selected.connect(func(path: String): line.text = path)


func path(variable: String) -> String:
	return paths[variable].text.strip_edges()


func lock(busy: bool, enabled: bool) -> void:
	budget.visible = enabled
	geometry.visible = enabled
	triangles.editable = not busy
	custom_buffer.disabled = busy
	raster.editable = not busy and custom_buffer.button_pressed
	nodes.editable = not busy
	bullet.editable = not busy
	resolution.disabled = busy
	fast.disabled = busy
	profile.disabled = busy
	compact.disabled = busy
	sd_assets.visible = enabled
	sd_assets.disabled = busy
	wheel_fit.visible = enabled
	wheel_fit.disabled = busy
	for i in paths.size():
		var key: String = paths.keys()[i]
		var editable := not busy and OS.get_environment(key).is_empty()
		paths[key].editable = editable
		buttons[i].disabled = not editable


func read_options() -> Dictionary:
	original = FileAccess.get_sha256(Exporter.OPTIONS_FILE) if FileAccess.file_exists(Exporter.OPTIONS_FILE) else ""
	var data := Exporter.project_options()
	if data.has("error"):
		return data
	# JSON decodes numbers as floats. Array.find compares Variant types.
	var factor = data.get("scale", 2)
	var valid: bool = (factor is int or factor is float) and int(factor) == factor and int(factor) in SCALES
	valid = valid and data.get("android_renderer", "") in RENDERERS
	for pair in [["nodes", nodes], ["bullet_kib", bullet], ["triangle_budget", triangles], ["raster_triangles", raster]]:
		var spin: SpinBox = pair[1]
		var n = data.get(pair[0], 5000 if spin == triangles or spin == raster else spin.max_value)
		if not (n is float or n is int) or n < spin.min_value or n > spin.max_value or int(n) != n or int(n) % int(spin.step) != 0:
			valid = false
		else:
			spin.value = n
	var instances = data.get("instances", 1)
	if not (instances is int or instances is float) or int(instances) != instances or instances < 1 or instances > 32:
		valid = false
		for key in ["wheel_visual_contact", "fast_paint", "profile", "compact_runtime", "sd_assets", "recycle"]:
			if not data.get(key, false) is bool:
				valid = false
		# Resolucao adaptativa da S31: false desliga; um objeto com max_scale,
		# budget_ms e recover_ms ajusta os limites. O Python valida os valores.
		var adaptive: Variant = data.get("adaptive", {})
		if not (adaptive is Dictionary or adaptive is bool):
			valid = false
		for key in data:
			if key not in ["version", "runtime", "nodes", "bullet_kib", "scale", "wheel_visual_contact", "fast_paint", "profile", "touch", "android_renderer", "compact_runtime", "sd_assets", "instances", "recycle", "triangle_budget", "raster_triangles", "adaptive"]:
				valid = false
	if not valid or not data.get("touch", "") is String:
		return {"error": "Opções inválidas em c3d.export.json. Confira os campos do arquivo."}
	# Preserve the scene pool settings when saving the visible budget.
	instance_options.clear()
	if data.has("instances"):
		instance_options.instances = int(instances)
	if data.has("recycle"):
		instance_options.recycle = data.recycle
	compact.button_pressed = data.get("compact_runtime", false)
	custom_buffer.button_pressed = data.has("raster_triangles")
	sd_assets.button_pressed = data.get("sd_assets", false)
	resolution.select(SCALES.find(int(factor)))
	wheel_fit.button_pressed = data.get("wheel_visual_contact", false)
	fast.button_pressed = data.get("fast_paint", false)
	profile.button_pressed = data.get("profile", false)
	return data


func options(runtime: String, touch: String, renderer: int) -> Dictionary:
	var data0: Dictionary = Exporter.project_options()
	var result := {
		"version": 1, "runtime": runtime, "touch": touch, "android_renderer": RENDERERS[renderer],
		"nodes": int(nodes.value), "bullet_kib": int(bullet.value), "scale": SCALES[resolution.selected],
		"fast_paint": fast.button_pressed, "profile": profile.button_pressed,
	}
	result.merge(instance_options)
	# Preservar a resolucao adaptativa salva: o painel nao a edita.
	for key in ["adaptive"]:
		if data0.has(key):
			result[key] = data0[key]
	if triangles.value != 5000:
		result.triangle_budget = int(triangles.value)
	if custom_buffer.button_pressed:
		result.raster_triangles = int(raster.value)
	if wheel_fit.button_pressed:
		result.wheel_visual_contact = true
	if compact.button_pressed:
		result.compact_runtime = true
	if sd_assets.button_pressed:
		result.sd_assets = true
	return result


func save_options(data: Dictionary) -> String:
	var file := Exporter.OPTIONS_FILE
	var current := FileAccess.get_sha256(file) if FileAccess.file_exists(file) else ""
	if current != original:
		return "c3d.export.json mudou no disco. Reabra o projeto antes de salvar."
	var temp := FileAccess.create_temp(FileAccess.WRITE, "c3d", "json")
	if not temp:
		return "Não foi possível preparar as opções."
	temp.store_string(JSON.stringify(data, "\t") + "\n")
	temp.flush()
	var staging := file + ".tmp"
	if FileAccess.file_exists(staging) or DirAccess.copy_absolute(temp.get_path_absolute(), staging) != OK:
		return "Não foi possível gravar " + staging
	if DirAccess.rename_absolute(staging, file) != OK:
		DirAccess.remove_absolute(staging)
		return "Não foi possível substituir " + file
	original = FileAccess.get_sha256(file)
	var settings := EditorInterface.get_editor_settings()
	for key in paths:
		if OS.get_environment(key).is_empty():
			settings.set_setting("c3d/tools/" + key.to_lower(), path(key))
	return ""
