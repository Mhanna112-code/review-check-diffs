extends Node
## Walkthrough: functions. In the PR each one is new, modified or removed, and is called by
## fn_direct() (changed, nothing changed calls it), by fn_chain() (changed, and called by
## fn_top(), also changed), or by no changed function ("alone").


const FN_STEP := 1   # unchanged: only here so the file has a value


func _ready() -> void:
	fn_untouched()
	fn_direct()
	fn_top()


func fn_untouched() -> void:
	print(fn_modified_alone())


func fn_direct() -> void:
	print(fn_modified_direct(), fn_new_direct())


func fn_top() -> void:
	print("fn_top runs fn_chain")
	fn_chain()


func fn_chain() -> void:
	print(fn_modified_chain(), fn_new_chain())


func fn_modified_alone() -> int:
	return 2


func fn_modified_direct() -> int:
	return 2


func fn_modified_chain() -> int:
	return 2


func fn_new_direct() -> int:
	return 4


func fn_new_chain() -> int:
	return 4


func _exit_tree() -> void:   # new; Godot calls it, so nothing in code does
	print("bye")
