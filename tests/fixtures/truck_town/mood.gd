extends Control
var trace := []

func _ready() -> void:
	%Day.toggled.connect(day_changed)
	%Night.toggled.connect(night_changed)
	%Night.pressed.connect(selected)

func day_changed(value: bool) -> void:
	trace.append("day")
	trace.append(value)

func night_changed(value: bool) -> void:
	trace.append("night")
	trace.append(value)

func selected() -> void:
	trace.append("pressed")

func sample() -> void:
	trace.append(%Sunrise.button_pressed)
	trace.append(%Day.button_pressed)
	trace.append(%Sunset.button_pressed)
	trace.append(%Night.button_pressed)
	trace.append(%SDFGI.button_pressed)
