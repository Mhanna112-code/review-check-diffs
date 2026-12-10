extends Node
## Walkthrough: preloaded scripts (const X := preload(...)). In the PR each one is new, modified or removed, and is named by
## preload_direct() (changed, nothing changed calls it), by preload_chain() (changed, and called by
## preload_top(), also changed), or by no changed function ("alone").


const PreloadModifiedAlone := preload("res://walk/consts.gd")
const PreloadModifiedDirect := preload("res://walk/consts.gd")
const PreloadModifiedChain := preload("res://walk/consts.gd")
const PreloadNewDirect := preload("res://walk/vars.gd")
const PreloadNewChain := preload("res://walk/vars.gd")


func _ready() -> void:
	preload_untouched()
	preload_direct()
	preload_top()


func preload_untouched() -> void:
	print(PreloadModifiedAlone)


func preload_direct() -> void:
	print(PreloadModifiedDirect, PreloadNewDirect)


func preload_top() -> void:
	print("preload_top runs preload_chain")
	preload_chain()


func preload_chain() -> void:
	print(PreloadModifiedChain, PreloadNewChain)
