extends Node
## Walkthrough: member variables (var). In the PR each one is new, modified or removed, and is named by
## var_direct() (changed, nothing changed calls it), by var_chain() (changed, and called by
## var_top(), also changed), or by no changed function ("alone").


var var_modified_alone := 2
var var_modified_direct := 2
var var_modified_chain := 2
var var_new_direct := 1
var var_new_chain := 1
@export var var_new_scene_only := 1   # nothing in code names it: only walk/stand.tscn sets it


func _ready() -> void:
	var_untouched()
	var_direct()
	var_top()


func var_untouched() -> void:
	print(var_modified_alone)


func var_direct() -> void:
	print(var_modified_direct, var_new_direct)


func var_top() -> void:
	print("var_top runs var_chain")
	var_chain()


func var_chain() -> void:
	print(var_modified_chain, var_new_chain)
