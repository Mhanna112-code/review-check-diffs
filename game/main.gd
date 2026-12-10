extends Node
## The starting script. Each case changes it (or adds its own files) in its own PR.

const SPEED := 6.0
var health := 100
var lives := 3
var armor := 10


func _ready() -> void:
	print(add(1, 2))
	print("ready")
	print(greet("diver"))
	print(health)


func add(a: int, b: int) -> int:
	print("adding")
	return a + b


func greet(who: String) -> String:
	return "hi " + who


func count_down() -> void:
	print(4)
	print(3)
	print(2)
	print(1)
