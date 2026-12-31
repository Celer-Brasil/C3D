extends Node2D

@onready var hero: Sprite2D = $Hero
@onready var bar: ProgressBar = $Bar
@onready var blip: AudioStreamPlayer = $Blip


func _ready() -> void:
	hero.frame = 2
	bar.value = 75
	blip.play()
