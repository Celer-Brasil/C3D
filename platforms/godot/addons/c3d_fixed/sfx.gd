@tool
extends Resource
## Um som curto de System.sfx. Em cada par, X = Hz (zero pausa) e Y = ms.
@export var enabled := true
@export var tones: Array[Vector2i] = []:
	set(value):
		tones = value
		emit_changed()
## Durante esta janela, efeitos de prioridade menor cedem a voz atual.
@export_range(0,10) var priority := 1
@export_range(0,3000,1,"suffix:ms") var protect_ms := 0
@export_group("Godot")
## Sintese opcional no PC para sons com ruido e queda de frequencia.
@export var transient := false
@export_range(1,3000,1,"suffix:ms") var duration_ms := 100
@export_range(20,10000,1,"suffix:Hz") var start_hz := 330
@export_range(20,10000,1,"suffix:Hz") var end_hz := 110
@export_range(0,1,0.01) var noise := 0.25
@export_range(0,1,0.01) var gain := 0.5


func describe(errors: PackedStringArray, label: String) -> Dictionary:
	var data := []
	var ms := 0
	var audible := false
	for tone in tones:
		if (tone.x != 0 and tone.x < 20) or tone.x > 20000 or tone.y < 1 or tone.y > 1000:
			errors.append(label + ": use 0 ou 20 a 20000 Hz e 1 a 1000 ms por trecho")
		ms += tone.y
		audible = audible or tone.x > 0
		data.append([tone.x,tone.y])
	if not audible or data.size() > 24 or ms > 3000:
		errors.append(label + ": inclua som em ate 24 trechos e 3000 ms")
	if priority < 0 or priority > 10 or protect_ms < 0 or protect_ms > ms:
		errors.append(label + ": confira prioridade e protecao dentro da duracao")
	if duration_ms < 1 or duration_ms > 3000 or mini(start_hz,end_hz) < 20 or maxi(start_hz,end_hz) > 10000 or not (noise >= 0 and noise <= 1 and gain >= 0 and gain <= 1):
		errors.append(label + ": perfil do Godot invalido")
	return {"tones":data,"ms":ms,"priority":priority,"protect":protect_ms,"enabled":enabled}


## Mesma onda quadrada, fase Q32 e envelope de MusicEngine::SfxVoice.next().
## Sem volume do aparelho. O codec da Guition S31 usa 16 kHz, o Bluetooth 44,1 kHz.
@warning_ignore("integer_division")
func samples(rate := 16000) -> PackedByteArray:
	var raw := PackedByteArray()
	var phase := 0
	var attack := rate / 1000
	var release := rate * 3 / 1000
	for tone in tones:
		var length := tone.y * rate / 1000
		var step := (tone.x << 32) / rate
		var offset := raw.size()
		raw.resize(offset + 2*length)
		for i in length:
			var value := 0
			if step:
				phase = (phase + step) & 0xffffffff
				value = -256 if phase & 0x80000000 else 256
				if i < attack:
					value = value*i/attack
				elif length-i < release:
					value = value*(length-i)/release
			raw.encode_s16(offset+2*i,value*48)
	return raw


func stream(board := false) -> AudioStreamWAV:
	var errors := PackedStringArray()
	describe(errors,"SFX")
	if errors:
		return null
	var wav := AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	if board or not transient:
		wav.mix_rate = 16000
		wav.data = samples()
		return wav
	wav.mix_rate = 22050
	var data := PackedByteArray()
	var n := roundi(wav.mix_rate * duration_ms * 0.001)
	data.resize(n*2)
	var phase := 0.0
	var hiss := 0.0
	var rng := RandomNumberGenerator.new()
	rng.seed = n
	for i in n:
		var t := i / float(n)
		phase += TAU * lerpf(start_hz,end_hz,sqrt(t)) / wav.mix_rate
		hiss = lerpf(hiss,rng.randf_range(-1,1),0.63)
		var attack := minf(1.0, i/34.0)
		var pulse := lerpf(sin(phase),hiss,noise) * attack * pow(1.0-t,3)
		data.encode_s16(2*i,roundi(pulse * gain * 32767))
	wav.data = data
	return wav
