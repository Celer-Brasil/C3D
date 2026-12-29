@tool
extends AcceptDialog
## Galeria de cenas Control com previa @tool. So instancia enquanto estiver aberta.
var grid := GridContainer.new()
var busca := LineEdit.new()
var lista := ScrollContainer.new()
var aviso := Label.new()
var escala := 1.0


func _ready() -> void:
	title = "C3D  /  Galeria de desafios"
	get_ok_button().text = "Fechar"
	escala = EditorInterface.get_editor_scale()
	var corpo := VBoxContainer.new()
	add_child(corpo)
	var faixa := HBoxContainer.new()
	corpo.add_child(faixa)
	busca.placeholder_text = "Buscar pelo título ou nome do arquivo"
	busca.clear_button_enabled = true
	busca.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	faixa.add_child(busca)
	faixa.add_child(aviso)
	corpo.add_child(lista)
	lista.size_flags_vertical = Control.SIZE_EXPAND_FILL
	lista.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	lista.follow_focus = true
	lista.add_child(grid)
	grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	grid.add_theme_constant_override("v_separation",roundi(8*escala))
	grid.add_theme_constant_override("h_separation",roundi(8*escala))
	lista.resized.connect(_ajustar)
	busca.text_changed.connect(_filtrar)
	busca.text_submitted.connect(_confirmar)
	visibility_changed.connect(_visibilidade)


func _visibilidade() -> void:
	if visible:
		busca.grab_focus.call_deferred()
	else:
		for filho in grid.get_children():
			grid.remove_child(filho)
			filho.queue_free()


func _ajustar() -> void:
	grid.columns = maxi(1,floori((lista.size.x-22*escala)/(262*escala)))


func _filtrar(termo: String) -> void:
	var total := 0
	for item in grid.get_children():
		item.visible = termo.strip_edges().is_empty() or item.tooltip_text.findn(termo.strip_edges()) >= 0
		if item.visible:
			total += 1
	aviso.text = "   %d de %d   " % [total,grid.get_child_count()]
	lista.scroll_vertical = 0


func _confirmar(_termo: String) -> void:
	for item in grid.get_children():
		if item.visible:
			item.pressed.emit()
			return


func _abrir(caminho: String) -> void:
	hide()
	EditorInterface.open_scene_from_path.call_deferred(caminho)


func _encaixar(botao: Button, cena: Control) -> void:
	var espaco := botao.size-Vector2(14,35)*escala
	var fator := minf(espaco.x/cena.size.x,espaco.y/cena.size.y)
	cena.scale = Vector2.ONE * maxf(0.01,fator)
	cena.position = Vector2((botao.size.x-cena.size.x*cena.scale.x)*0.5,6*escala).round()


func mostrar(pasta: String) -> void:
	if not pasta.begins_with("res://") or not DirAccess.dir_exists_absolute(pasta):
		push_error("C3D: confira a pasta de desafios em c3d_fixed/gallery")
		return
	if visible:
		return
	for arquivo in DirAccess.get_files_at(pasta):
		if arquivo.get_extension() != "tscn":
			continue
		var caminho := pasta.path_join(arquivo)
		var recurso := load(caminho) as PackedScene
		if not recurso:
			continue
		var cena := recurso.instantiate()
		if not cena is Control or cena.size.x <= 0 or cena.size.y <= 0:
			cena.free()
			continue
		var botao := Button.new()
		botao.custom_minimum_size = Vector2(254,178)*escala
		botao.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		botao.clip_contents = true
		botao.pressed.connect(_abrir.bind(caminho))
		grid.add_child(botao)
		# Redimensionar a moldura mantem a raiz da cena em pixels do jogo.
		var previa := Control.new()
		previa.size = cena.size
		previa.mouse_behavior_recursive = Control.MOUSE_BEHAVIOR_DISABLED
		botao.add_child(previa)
		previa.add_child(cena)
		var rotulo := Label.new()
		rotulo.text = cena.titulo_galeria() if cena.has_method("titulo_galeria") else arquivo.get_basename()
		rotulo.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		rotulo.mouse_filter = Control.MOUSE_FILTER_IGNORE
		rotulo.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
		rotulo.offset_top = -29*escala
		botao.add_child(rotulo)
		botao.tooltip_text = rotulo.text+"  /  "+arquivo
		botao.resized.connect(_encaixar.bind(botao,previa))
		_encaixar(botao,previa)
	busca.clear()
	_filtrar("")
	popup_centered_clamped(Vector2i(1180*escala,780*escala),0.88)
