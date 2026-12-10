extends Node
## The starting script. Each case changes it (or adds its own files) in its own PR.


func _ready() -> void:
	print(add(1, 2))
	print(greet("diver"))
	print(double(4))


func add(a: int, b: int) -> int:
	return a + b


func double(n: int) -> int:
	return n * 2


func greet(who: String) -> String:
	return "hello " + who
