extends Node
## The starting script. Each case changes it (or adds its own files) in its own PR.

const SPEED := 5.0
var health := 100
const JUMP := 8.0
var lives := 3


func _ready() -> void:
	print(add(2, 3))
	print(greet("diver"))
	print(lives)
	print("done")


func add(a: int, b: int) -> int:
	var sum := a + b
	return sum


func greet(who: String) -> String:
	return "hello " + who
