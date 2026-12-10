extends Node
class_name WalkExtras
## Walkthrough: everything else the map shows. (This line and class_name changed in the PR:
## lines outside functions and members.)

var extras_pick_handler := extras_pick   # new: holds a function, so extras_pick is "used by" it


func _ready() -> void:
	extras_first()
	extras_second()
	extras_note()
	extras_doc()


func extras_first() -> void:
	print(extras_shared(), extras_pick_handler.call())


func extras_second() -> void:
	print(extras_shared() * 2)
	call("extras_named_in_string")


func extras_shared() -> int:   # modified, called by two changed functions: two copies, one tick
	return 20


func extras_pick() -> int:
	return 7


func extras_named_in_string() -> int:   # only a string names it: call("extras_named_in_string")
	return 3


func extras_note() -> void:
	# only this comment changed in the PR
	print("note")


## Only this ## line changed in the PR.
func extras_doc() -> void:
	print("doc")
