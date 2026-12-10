extends Node
## The starting script. Each case changes it (or adds its own files) in its own PR.


func _ready() -> void:
	print(add(1, 2))
	print(greet("diver"))


func add(a: int, b: int) -> int:
	return a + b


func greet(who: String) -> String:
	return "hello " + who
