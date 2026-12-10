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
	print(fn_modified_direct(), fn_removed_direct())


func fn_top() -> void:
	fn_chain()


func fn_chain() -> void:
	print(fn_modified_chain(), fn_removed_chain())


func fn_modified_alone() -> int:
	return 1


func fn_modified_direct() -> int:
	return 1


func fn_modified_chain() -> int:
	return 1


func fn_removed_direct() -> int:
	return 3


func fn_removed_chain() -> int:
	return 3


func _input(_event: InputEvent) -> void:   # removed in the PR; only Godot called it
	pass
