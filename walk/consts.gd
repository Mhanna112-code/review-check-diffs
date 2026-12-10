extends Node
## Walkthrough: constants (const). In the PR each one is new, modified or removed, and is named by
## const_direct() (changed, nothing changed calls it), by const_chain() (changed, and called by
## const_top(), also changed), or by no changed function ("alone").


const CONST_MODIFIED_ALONE := 1.5
const CONST_MODIFIED_DIRECT := 1.5
const CONST_MODIFIED_CHAIN := 1.5
const CONST_REMOVED_ALONE := 1.5
const CONST_REMOVED_DIRECT := 1.5
const CONST_REMOVED_CHAIN := 1.5


func _ready() -> void:
	const_untouched()
	const_direct()
	const_top()


func const_untouched() -> void:
	print(CONST_MODIFIED_ALONE)


func const_direct() -> void:
	print(CONST_MODIFIED_DIRECT, CONST_REMOVED_DIRECT)


func const_top() -> void:
	const_chain()


func const_chain() -> void:
	print(CONST_MODIFIED_CHAIN, CONST_REMOVED_CHAIN)
