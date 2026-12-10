extends Node
## Walkthrough: preloaded scripts (const X := preload(...)). In the PR each one is new, modified or removed, and is named by
## preload_direct() (changed, nothing changed calls it), by preload_chain() (changed, and called by
## preload_top(), also changed), or by no changed function ("alone").


const PreloadModifiedAlone := preload("res://walk/vars.gd")
const PreloadModifiedDirect := preload("res://walk/vars.gd")
const PreloadModifiedChain := preload("res://walk/vars.gd")
const PreloadRemovedAlone := preload("res://walk/vars.gd")
const PreloadRemovedDirect := preload("res://walk/vars.gd")
const PreloadRemovedChain := preload("res://walk/vars.gd")


func _ready() -> void:
	preload_untouched()
	preload_direct()
	preload_top()


func preload_untouched() -> void:
	print(PreloadModifiedAlone)


func preload_direct() -> void:
	print(PreloadModifiedDirect, PreloadRemovedDirect)


func preload_top() -> void:
	preload_chain()


func preload_chain() -> void:
	print(PreloadModifiedChain, PreloadRemovedChain)
