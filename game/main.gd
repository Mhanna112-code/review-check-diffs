extends Node
## The starting script. Each case changes it (or adds its own files) in its own PR.

const SPEED := 5.0
var health := 100
const JUMP := 8.0
var lives := 5
## Starts the game.
## (the entry point)
func _ready() -> void:  # entry point
	print(add(1, 2))
	print(greet("diver"))
	print(health)
	print(lives)


func add(a: int, b: int) -> int:
	return a + b


func greet(who: String) -> String:
	return "hello " + who
